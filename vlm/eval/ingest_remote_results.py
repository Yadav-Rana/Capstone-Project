"""Turn raw remote-engine generations into a scoreable bench results dir.

The Kaggle 7B kernel (kaggle/kernel_extract_7b.py) only generates - it ships
back <page>.<prompt>.raw.txt + .gen.json. This script does the half the local
benchmark runner does after generation, with the SAME shared code (parse ->
adapter box normalization -> contract validation) and writes the exact file
set score_benchmark.py expects (<page>.json / .raw.txt / .meta.json), so the
scorer runs on 7B results completely unchanged.

Usage (from vlm/):
    uv run python eval/ingest_remote_results.py --src <downloaded-kernel-output> \
        --prompt v2 --out bench-7b-v2

Models often wrap JSON in ```fences - stripped before parsing (recorded in
meta as fenced=true). Image dimensions come from the .gen.json (recorded at
staging time from the very files the kernel saw).
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

VLM_DIR = Path(__file__).resolve().parents[1]

def _load(name: str) -> object:
    spec = importlib.util.spec_from_file_location(
        name, VLM_DIR / "contract" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

validate = _load("validate").validate
normalize_boxes = _load("adapter").normalize_boxes

FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True,
                    help="dir with <page>.<prompt>.raw.txt + .gen.json from the kernel")
    ap.add_argument("--prompt", choices=["v1", "v2"], required=True)
    ap.add_argument("--out", required=True,
                    help="results dir name under eval/results/, e.g. bench-7b-v2")
    args = ap.parse_args()

    out_dir = VLM_DIR / "eval" / "results" / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    raws = sorted(args.src.glob(f"*.{args.prompt}.raw.txt"))
    if not raws:
        print(f"no *.{args.prompt}.raw.txt in {args.src}", file=sys.stderr)
        return 1

    for raw_path in raws:
        stem = raw_path.name[:-len(f".{args.prompt}.raw.txt")]
        gen = json.loads(
            (args.src / f"{stem}.{args.prompt}.gen.json").read_text(encoding="utf-8"))
        raw = raw_path.read_text(encoding="utf-8")
        m = FENCE.match(raw)
        body, fenced = (m.group(1), True) if m else (raw, False)

        parsed, parse_error, audit, errors = None, None, None, ["no parseable output"]
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as e:
            parse_error = str(e)
        if isinstance(parsed, dict):
            width, height = gen["image_size"]
            audit = normalize_boxes(parsed, width, height)
            errors = validate(parsed)

        (out_dir / f"{stem}.raw.txt").write_text(raw, encoding="utf-8")
        if parsed is not None:
            (out_dir / f"{stem}.json").write_text(
                json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            (out_dir / f"{stem}.json").unlink(missing_ok=True)
        meta = {
            "file": gen["file"],
            "model": gen["model"],
            "seconds": gen["seconds"],
            "eval_count": gen.get("completion_tokens"),
            "image_size": gen["image_size"],
            "parse_error": parse_error,
            "box_audit": audit,
            "contract_errors": errors,
            "item_count": len(parsed.get("items", [])) if isinstance(parsed, dict) else None,
            "prompt": args.prompt,
            "fenced": fenced,
            "engine": "kaggle-7b",
        }
        (out_dir / f"{stem}.meta.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8")

        status = "PARSE-FAIL" if parsed is None else (
            "VALID" if not errors else f"SCHEMA-FAIL({len(errors)})")
        print(f"{stem}: {status}  items={meta['item_count']}", flush=True)

    print(f"\ningested {len(raws)} pages -> {out_dir}")
    print(f"score with: uv run python eval/score_benchmark.py --dir "
          f"eval/results/{args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
