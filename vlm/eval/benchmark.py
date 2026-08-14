"""Step-4 mini-benchmark runner: extract N pages with the local 3B engine.

Usage (from vlm/):
    uv run python eval/benchmark.py              # run the next 3 outstanding pages
    uv run python eval/benchmark.py --limit 2    # run only 2 this time
    uv run python eval/benchmark.py --pages 16   # widen the sample, still 3 at a time
    uv run python eval/benchmark.py --prompt v2  # prompt version (results kept separate)
    uv run python eval/benchmark.py --num-ctx 16384  # bigger context window
                                                 # (results kept separate too)

A page costs ~5-15 min on CPU, so runs are deliberately small: --limit caps how
many pages are RUN per invocation (default 3), while --pages fixes which pages
are in the sample. Re-run the command to extend coverage - already-completed
pages are skipped and don't consume the budget, so the run is resumable and
incremental.

Pages are stride-sampled from eval/data/lab-reports/manifest.jsonl (deterministic:
index i*403//N), so the sample spans the whole set rather than clustering.

Per page this does what the LocalEngine adapter will do in production:
  1. schema-mode generation, but with the box range cap REMOVED from the grammar
     (a 0-1000 cap mangles the model's pixel coordinates instead of scaling them
     - see PLAN.md section 2); structure is still fully constrained.
  2. adapter step: normalize pixel boxes to contract space (0-1000) using the
     known image dimensions; out-of-range coords are clamped but counted first,
     ordering problems are left as-is for validation to flag (never silently fix).
  3. validate against the unrelaxed contract.

Outputs in eval/results/bench-3b-<prompt>/:
    <page>.json       adapter-normalized contract JSON
    <page>.raw.txt    raw model text (pre-adapter evidence)
    <page>.meta.json  timing, contract errors, box audit counts
"""

import argparse
import base64
import importlib.util
import json
import sys
import time
from pathlib import Path

import requests
from PIL import Image

VLM_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = VLM_DIR / "eval" / "data" / "lab-reports"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5vl:3b"


def _load(name: str) -> object:
    spec = importlib.util.spec_from_file_location(
        name, VLM_DIR / "contract" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate = _load("validate").validate
_adapter = _load("adapter")
relaxed_schema, normalize_boxes = _adapter.relaxed_schema, _adapter.normalize_boxes


def select_pages(n: int) -> list[dict]:
    rows = [json.loads(l) for l in
            (DATA_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    n = min(n, len(rows))  # a stride over more pages than exist would repeat rows
    return [rows[i * len(rows) // n] for i in range(n)]


def post_with_retry(payload: dict, attempts: int = 3) -> requests.Response:
    """A dropped/restarted Ollama server should cost a retry, not a page.
    Backs off and waits for the API to answer again before re-sending."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            resp = requests.post(OLLAMA_URL, json=payload, timeout=2400)
            resp.raise_for_status()
            return resp
        except requests.RequestException as e:
            last = e
            if attempt == attempts:
                break
            print(f"    retry {attempt}/{attempts - 1} after {type(e).__name__}",
                  flush=True)
            for _ in range(30):  # up to ~60s for the server to come back
                time.sleep(2)
                try:
                    requests.get(OLLAMA_URL.replace("/api/generate", "/api/tags"),
                                 timeout=5).raise_for_status()
                    break
                except requests.RequestException:
                    continue
    raise last  # type: ignore[misc]


def run_page(entry: dict, prompt: str, grammar: dict, num_ctx: int) -> dict:
    image_path = DATA_DIR / entry["file"]
    with Image.open(image_path) as im:
        width, height = im.size
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "images": [base64.b64encode(image_path.read_bytes()).decode()],
        "stream": False,
        "format": grammar,
        "options": {"temperature": 0, "num_ctx": num_ctx},
    }
    t0 = time.time()
    resp = post_with_retry(payload)
    elapsed = time.time() - t0
    body = resp.json()
    raw = body.get("response", "")

    parsed, parse_error, audit, errors = None, None, None, ["no parseable output"]
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        parse_error = str(e)
    if isinstance(parsed, dict):
        audit = normalize_boxes(parsed, width, height)
        errors = validate(parsed)

    return {
        "file": entry["file"],
        "model": MODEL,
        "seconds": round(elapsed, 1),
        "eval_count": body.get("eval_count"),
        "image_size": [width, height],
        "raw": raw,
        "parsed": parsed,
        "parse_error": parse_error,
        "box_audit": audit,
        "contract_errors": errors,
        "item_count": len(parsed.get("items", [])) if isinstance(parsed, dict) else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=12,
                    help="size of the stride sample (which pages are in scope)")
    ap.add_argument("--limit", type=int, default=3,
                    help="max pages to actually RUN this invocation; already-done "
                         "pages don't consume it. A page takes ~5-15 min on CPU, "
                         "so keep this small and run repeatedly to extend coverage.")
    ap.add_argument("--redo", action="store_true", help="re-run pages that already have results")
    ap.add_argument("--prompt", choices=["v1", "v2"], default="v1",
                    help="prompt version; results go to bench-3b-<version> so "
                         "versions never overwrite each other")
    ap.add_argument("--num-ctx", type=int, default=8192,
                    help="Ollama context window; non-default runs get their own "
                         "results dir (bench-3b-<prompt>-ctx<N>k) so configurations "
                         "never overwrite each other")
    args = ap.parse_args()

    prompt = (VLM_DIR / "prompts" / f"extract_{args.prompt}.md").read_text(encoding="utf-8")
    ctx_tag = "" if args.num_ctx == 8192 else f"-ctx{args.num_ctx // 1024}k"
    results_dir = VLM_DIR / "eval" / "results" / f"bench-3b-{args.prompt}{ctx_tag}"
    grammar = relaxed_schema()
    results_dir.mkdir(parents=True, exist_ok=True)
    selection = select_pages(args.pages)

    todo = [e for e in selection
            if args.redo or not (results_dir / f"{Path(e['file']).stem}.meta.json").exists()]
    budget = todo[:args.limit] if args.limit else todo
    print(f"sample: {len(selection)} pages | already done: "
          f"{len(selection) - len(todo)} | running now: {len(budget)}"
          + (f" (of {len(todo)} outstanding)" if len(budget) < len(todo) else ""),
          flush=True)
    # "done" means a meta exists - a parse-failed page has one but no contract
    # JSON, and skipping it silently would make the sample look complete
    unparsed = [e["file"] for e in selection if e not in todo
                and not (results_dir / f"{Path(e['file']).stem}.json").exists()]
    if unparsed:
        print(f"WARNING: {len(unparsed)} done page(s) have no parseable result: "
              + ", ".join(unparsed) + " - re-run those with --redo", flush=True)
    if not budget:
        print("nothing to run - all sampled pages have results", flush=True)
        return 0
    print("running: " + ", ".join(e["file"] for e in budget), flush=True)

    failures = 0
    for i, entry in enumerate(budget, 1):
        stem = Path(entry["file"]).stem
        meta_path = results_dir / f"{stem}.meta.json"
        print(f"[{i}/{len(budget)}] {entry['file']} ...", flush=True)
        try:
            r = run_page(entry, prompt, grammar, args.num_ctx)
        except requests.RequestException as e:
            print(f"    ERROR {e}", flush=True)
            failures += 1
            continue

        (results_dir / f"{stem}.raw.txt").write_text(r["raw"], encoding="utf-8")
        if r["parsed"] is not None:
            (results_dir / f"{stem}.json").write_text(
                json.dumps(r["parsed"], indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            # a parse failure must not leave an earlier run's doc behind for
            # the scorer to mistake for this run's output
            (results_dir / f"{stem}.json").unlink(missing_ok=True)
        meta = {k: r[k] for k in
                ("file", "model", "seconds", "eval_count", "image_size",
                 "parse_error", "box_audit", "contract_errors", "item_count")}
        meta["prompt"] = args.prompt
        meta["num_ctx"] = args.num_ctx
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        status = "PARSE-FAIL" if r["parsed"] is None else (
            "VALID" if not r["contract_errors"] else "SCHEMA-FAIL")
        if status != "VALID":
            failures += 1
        print(f"    {status}  {r['seconds']}s  items={r['item_count']}  "
              f"box_audit={r['box_audit']}", flush=True)
        for e in (r["contract_errors"] or [])[:5]:
            print(f"      - {e}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
