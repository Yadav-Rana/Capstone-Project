"""Run the extraction prompt against local Ollama (qwen2.5vl:3b) and validate.

Usage (from vlm/):
    uv run python local/run_extract.py eval/data/lab-reports/test_00003.jpg [more images...]
    uv run python local/run_extract.py --mode json eval/data/lab-reports/test_00003.jpg

Modes (the step-3 open question: which JSON enforcement holds up):
    plain  - prompt only, parse whatever comes back (default)
    json   - Ollama `format: "json"` (grammar-constrained to valid JSON, not our schema)
    schema - Ollama structured outputs with the contract grammar - box range cap
             stripped, since a grammar-clamped box mangles pixel coords (PLAN.md §2)

Whatever the mode, parsed output goes through the adapter step (pixel boxes ->
contract 0-1000 space) before validation - the same path production engines take.

Outputs land in eval/results/local-3b/:
    <image>.<prompt>.<mode>.json      adapter-normalized contract JSON (only if parseable)
    <image>.<prompt>.<mode>.raw.txt   raw model text (always, evidence for the worklog)
    <image>.<prompt>.<mode>.meta.json timing, mode, options, box audit, validation errors
(files from before the --prompt flag carry no version tag; those are all v1)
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
RESULTS_DIR = VLM_DIR / "eval" / "results" / "local-3b"
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5vl:3b"


# contract/ has no package; load its modules by path
def _load(name: str) -> object:
    spec = importlib.util.spec_from_file_location(
        name, VLM_DIR / "contract" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validate = _load("validate").validate
_adapter = _load("adapter")
relaxed_schema, normalize_boxes = _adapter.relaxed_schema, _adapter.normalize_boxes


def strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip()


def run_one(image_path: Path, prompt: str, mode: str, model: str,
            options: dict) -> dict:
    with Image.open(image_path) as im:
        width, height = im.size
    payload = {
        "model": model,
        "prompt": prompt,
        "images": [base64.b64encode(image_path.read_bytes()).decode()],
        "stream": False,
        "options": options,
    }
    if mode == "json":
        payload["format"] = "json"
    elif mode == "schema":
        payload["format"] = relaxed_schema()

    t0 = time.time()
    resp = requests.post(OLLAMA_URL, json=payload, timeout=1800)
    resp.raise_for_status()
    elapsed = time.time() - t0
    body = resp.json()
    raw = body.get("response", "")

    parsed, parse_error, audit = None, None, None
    try:
        parsed = json.loads(strip_fences(raw))
    except json.JSONDecodeError as e:
        parse_error = str(e)

    errors = ["not a JSON object"]
    if isinstance(parsed, dict):
        audit = normalize_boxes(parsed, width, height)
        errors = validate(parsed)
    return {
        "image": image_path.name,
        "model": model,
        "mode": mode,
        "seconds": round(elapsed, 1),
        "eval_count": body.get("eval_count"),
        "raw": raw,
        "parsed": parsed,
        "parse_error": parse_error,
        "box_audit": audit,
        "contract_errors": errors,
        "item_count": len(parsed.get("items", [])) if isinstance(parsed, dict) else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--mode", choices=["plain", "json", "schema"], default="plain")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--prompt", choices=["v1", "v2"], default="v1")
    ap.add_argument("--num-ctx", type=int, default=8192,
                    help="context window; the repetition-loop pages exhausted 8192")
    ap.add_argument("--repeat-penalty", type=float, default=None,
                    help="Ollama repeat_penalty; unset means model default. "
                         "Only for the loop-page experiment - a penalty can "
                         "distort faithful transcription of repeated values")
    args = ap.parse_args()

    prompt = (VLM_DIR / "prompts" / f"extract_{args.prompt}.md").read_text(encoding="utf-8")
    options = {"temperature": 0, "num_ctx": args.num_ctx}
    if args.repeat_penalty is not None:
        options["repeat_penalty"] = args.repeat_penalty
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    failures = 0

    for img in args.images:
        if not img.exists():
            print(f"SKIP {img} (not found)")
            failures += 1
            continue
        print(f"--- {img.name} [{args.mode}] ...", flush=True)
        r = run_one(img, prompt, args.mode, args.model, options)
        stem = f"{img.stem}.{args.prompt}.{args.mode}"

        (RESULTS_DIR / f"{stem}.raw.txt").write_text(r["raw"], encoding="utf-8")
        if r["parsed"] is not None:
            (RESULTS_DIR / f"{stem}.json").write_text(
                json.dumps(r["parsed"], indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            # a parse failure must not leave an earlier run's doc behind
            (RESULTS_DIR / f"{stem}.json").unlink(missing_ok=True)
        meta = {k: r[k] for k in
                ("image", "model", "mode", "seconds", "eval_count",
                 "parse_error", "box_audit", "contract_errors", "item_count")}
        meta["prompt"] = args.prompt
        meta["options"] = options
        (RESULTS_DIR / f"{stem}.meta.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8")

        status = "PARSE-FAIL" if r["parsed"] is None else (
            "VALID" if not r["contract_errors"] else "SCHEMA-FAIL")
        if status != "VALID":
            failures += 1
        print(f"    {status}  {r['seconds']}s  items={r['item_count']}")
        for e in (r["contract_errors"] or [])[:5]:
            print(f"      - {e}")
        if r["parse_error"]:
            print(f"      - parse: {r['parse_error']}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
