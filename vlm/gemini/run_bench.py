"""Step-6 parity runner: extract the stride-sample pages with Gemini.

The third engine (PLAN.md step 6 - adapter parity test). Same rules as the
other two: the prompt file is sent VERBATIM, generation is unconstrained JSON
(response_mime_type only - never a schema that could clamp box ranges, see
PLAN.md section 2), and the shared parse -> adapter -> validate path plus the
unchanged scorer judge the output, so all three engines are compared by
identical referees.

Usage (from vlm/):
    uv run python gemini/run_bench.py                 # v2 prompt, all 12 stride pages
    uv run python gemini/run_bench.py --prompt v1     # v1 control
    uv run python gemini/run_bench.py --limit 1       # confirmation run (one page)
    uv run python gemini/run_bench.py --box-space norm1000-yx --redo

API key, first hit wins: env var GEMINI_API_KEY -> GEMINI_API_KEY= line in
vlm/.env (gitignored - NEVER commit it) -> ~/.gemini/api_key (outside the
repo, same pattern as the HF token). Free tier: ~10 RPM - the runner sleeps
between pages and honors Retry-After on 429.

Model note (2026-08-15): gemini-2.5-flash still appears in ListModels but
generateContent returns 404 "no longer available to new users" on fresh
accounts - the default is pinned to gemini-3.7-flash (newest stable Flash;
pinned, not the floating -latest alias, so the benchmark is reproducible).
thinkingBudget 0 is requested but 3.7 keeps a small thinking floor anyway
(~60 tokens observed) - actual thoughts_tokens is recorded per page.

Box convention is UNCONFIRMED until an overlay says otherwise (the per-engine
rule from PLAN.md section 3). Gemini's documented native grounding space is
[ymin, xmin, ymax, xmax] normalized 0-1000 - different from BOTH Qwen engines
- but prompt v2 asks for [x0, y0, x1, y1] pixels, and which one wins must be
observed, not assumed. --box-space picks the interpretation:
    pixel        [x0,y0,x1,y1] in original-image pixels (prompt v2's ask; default)
    norm1000     [x0,y0,x1,y1] already 0-1000 (obeys prompt order, native scale)
    norm1000-yx  [y0,x0,y1,x1] 0-1000 (Gemini native) - swapped to x-first here
Run one page, check the raw coords + overlay, then commit to the right flag
for the full run. The adapter's suspect_normalized audit flags 0-1000-looking
boxes under --box-space pixel.

Outputs in eval/results/bench-gemini-<prompt>/:
    <page>.json       adapter-normalized contract JSON
    <page>.raw.txt    raw model text (pre-adapter evidence)
    <page>.meta.json  timing, tokens, contract errors, box audit, box space
"""

import argparse
import base64
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import requests
from PIL import Image

VLM_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = VLM_DIR / "eval" / "data" / "lab-reports"
API_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
           "{model}:generateContent")


def _load(name: str) -> object:
    spec = importlib.util.spec_from_file_location(
        name, VLM_DIR / "contract" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate = _load("validate").validate
normalize_boxes = _load("adapter").normalize_boxes


def api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        env_file = VLM_DIR / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                name, _, value = line.partition("=")
                if name.strip() == "GEMINI_API_KEY":
                    key = value.strip().strip('"').strip("'")
                    break
    if not key:
        key_file = Path.home() / ".gemini" / "api_key"
        if key_file.exists():
            key = key_file.read_text(encoding="utf-8").strip()
    if not key:
        sys.exit("no API key: set GEMINI_API_KEY, add GEMINI_API_KEY=... to "
                 "vlm/.env (gitignored), or write the key to ~/.gemini/api_key")
    return key


# Same stride formula as eval/benchmark.py - identical pages across engines.
def select_pages(n: int) -> list[dict]:
    rows = [json.loads(l) for l in
            (DATA_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    n = min(n, len(rows))
    return [rows[i * len(rows) // n] for i in range(n)]


def post_with_retry(url: str, payload: dict, key: str,
                    attempts: int = 4) -> requests.Response:
    """429s are expected on the free tier - honor Retry-After; 5xx get a
    fixed backoff. 4xx other than 429 are real errors and raise at once.
    The key goes in the x-goog-api-key header, never the URL: requests puts
    the URL in every HTTPError message and those get printed."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            resp = requests.post(url, json=payload, timeout=300,
                                 headers={"x-goog-api-key": key})
            if resp.status_code == 429 or resp.status_code >= 500:
                wait = int(resp.headers.get("Retry-After", 0)) or 30
                if attempt < attempts:
                    print(f"    HTTP {resp.status_code}, retrying in {wait}s "
                          f"({attempt}/{attempts - 1})", flush=True)
                    time.sleep(wait)
                    continue
            resp.raise_for_status()
            return resp
        except requests.RequestException as e:
            last = e
            if attempt == attempts:
                break
            print(f"    retry {attempt}/{attempts - 1} after {type(e).__name__}",
                  flush=True)
            time.sleep(15)
    raise last  # type: ignore[misc]


def reorient_boxes(doc: dict, box_space: str, width: int, height: int) -> dict:
    """Apply the chosen convention, then the SAME shared normalize_boxes as
    every other engine. norm1000* treat coords as already contract-scaled
    (divisor 1000); norm1000-yx swaps Gemini's y-first order to x-first
    before normalization so the audit sees well-formed boxes."""
    if box_space == "norm1000-yx":
        for item in doc.get("items", []):
            box = item.get("box")
            if isinstance(box, list) and len(box) == 4:
                y0, x0, y1, x1 = box
                item["box"] = [x0, y0, x1, y1]
    if box_space == "pixel":
        return normalize_boxes(doc, width, height)
    return normalize_boxes(doc, 1000, 1000)


def run_page(entry: dict, prompt: str, args: argparse.Namespace, key: str) -> dict:
    image_path = DATA_DIR / entry["file"]
    with Image.open(image_path) as im:
        width, height = im.size
    mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"
    payload = {
        "contents": [{"parts": [
            {"inline_data": {"mime_type": mime,
                             "data": base64.b64encode(image_path.read_bytes()).decode()}},
            {"text": prompt},
        ]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "maxOutputTokens": 8192,
            "thinkingConfig": {"thinkingBudget": args.thinking_budget},
        },
    }
    t0 = time.time()
    resp = post_with_retry(API_URL.format(model=args.model), payload, key)
    elapsed = time.time() - t0
    body = resp.json()
    # Thinking models may interleave thought parts - keep only answer text.
    try:
        parts = body["candidates"][0]["content"]["parts"]
        raw = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    except (KeyError, IndexError):
        raw = ""
    usage = body.get("usageMetadata", {})
    finish = (body.get("candidates") or [{}])[0].get("finishReason")

    parsed, parse_error, audit, errors = None, None, None, ["no parseable output"]
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        parse_error = str(e)
    if isinstance(parsed, dict):
        audit = reorient_boxes(parsed, args.box_space, width, height)
        errors = validate(parsed)

    return {
        "file": entry["file"],
        "model": args.model,
        "seconds": round(elapsed, 1),
        "eval_count": usage.get("candidatesTokenCount"),
        "thoughts_tokens": usage.get("thoughtsTokenCount"),
        "finish_reason": finish,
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
    ap.add_argument("--pages", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0,
                    help="max pages to RUN this invocation (0 = all outstanding); "
                         "a page takes seconds here, unlike the CPU engine")
    ap.add_argument("--redo", action="store_true",
                    help="re-run pages that already have results")
    ap.add_argument("--prompt", choices=["v1", "v2"], default="v2",
                    help="prompt version; results go to bench-gemini-<version>")
    ap.add_argument("--model", default="gemini-3.7-flash",
                    help="free-tier vision model id (see model note above)")
    ap.add_argument("--box-space", choices=["pixel", "norm1000", "norm1000-yx"],
                    default="pixel", help="box convention (see module docstring); "
                    "confirm by overlay before trusting a full run")
    ap.add_argument("--thinking-budget", type=int, default=0,
                    help="Gemini thinking token budget; 0 = off, for parity with "
                         "the greedy no-thinking Qwen engines")
    ap.add_argument("--tag", default="",
                    help="results folder suffix, so another model does not "
                         "overwrite the pinned model's results")
    ap.add_argument("--sleep", type=float, default=7.0,
                    help="seconds between calls, keeps under the ~10 RPM free tier")
    args = ap.parse_args()

    key = api_key()
    prompt = (VLM_DIR / "prompts" / f"extract_{args.prompt}.md").read_text(encoding="utf-8")
    suffix = f"-{args.tag}" if args.tag else ""
    results_dir = VLM_DIR / "eval" / "results" / f"bench-gemini-{args.prompt}{suffix}"
    results_dir.mkdir(parents=True, exist_ok=True)
    selection = select_pages(args.pages)

    todo = [e for e in selection
            if args.redo or not (results_dir / f"{Path(e['file']).stem}.meta.json").exists()]
    budget = todo[:args.limit] if args.limit else todo
    print(f"sample: {len(selection)} pages | already done: "
          f"{len(selection) - len(todo)} | running now: {len(budget)}", flush=True)
    if not budget:
        print("nothing to run - all sampled pages have results", flush=True)
        return 0

    failures = 0
    for i, entry in enumerate(budget, 1):
        stem = Path(entry["file"]).stem
        print(f"[{i}/{len(budget)}] {entry['file']} ...", flush=True)
        try:
            r = run_page(entry, prompt, args, key)
        except requests.RequestException as e:
            print(f"    ERROR {e}", flush=True)
            failures += 1
            continue

        (results_dir / f"{stem}.raw.txt").write_text(r["raw"], encoding="utf-8")
        if r["parsed"] is not None:
            (results_dir / f"{stem}.json").write_text(
                json.dumps(r["parsed"], indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            (results_dir / f"{stem}.json").unlink(missing_ok=True)
        meta = {k: r[k] for k in
                ("file", "model", "seconds", "eval_count", "thoughts_tokens",
                 "finish_reason", "image_size", "parse_error", "box_audit",
                 "contract_errors", "item_count")}
        meta["prompt"] = args.prompt
        meta["box_space"] = args.box_space
        meta["engine"] = "gemini"
        (results_dir / f"{stem}.meta.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8")

        status = "PARSE-FAIL" if r["parsed"] is None else (
            "VALID" if not r["contract_errors"] else "SCHEMA-FAIL")
        if status != "VALID":
            failures += 1
        print(f"    {status}  {r['seconds']}s  items={r['item_count']}  "
              f"box_audit={r['box_audit']}", flush=True)
        for e in (r["contract_errors"] or [])[:5]:
            print(f"      - {e}", flush=True)
        if i < len(budget):
            time.sleep(args.sleep)

    print(f"\nscore with: uv run python eval/score_benchmark.py --dir "
          f"eval/results/bench-gemini-{args.prompt}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
