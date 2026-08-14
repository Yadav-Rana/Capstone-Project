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

Box convention (confirmed by overlay, train_00401 v2, 2026-08-15): the 7B via
transformers emits pixel coords in the PROCESSOR-RESIZED image - Qwen's native
grounding space - not the original image the 3B-via-Ollama used. The processor
shrinks each page to <= MAX_PIXELS via smart_resize (28-multiple dims), so
boxes here are normalized against those resized dims, replicated by
smart_resize() below with the same MIN/MAX_PIXELS the kernel passes to
AutoProcessor. Normalizing against the original dims squashes every box
toward the top-left by the resize factor (~2x on these pages).
"""

import argparse
import importlib.util
import json
import math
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

# Mirrors qwen-vl-utils smart_resize and the kernel's AutoProcessor config
# (kaggle/kernel_extract_7b.py MIN_PIXELS/MAX_PIXELS) - the space the 7B's
# box coordinates live in.
FACTOR = 28
MIN_PIXELS = 256 * 28 * 28
MAX_PIXELS = 1280 * 28 * 28


def smart_resize(width: int, height: int) -> tuple[int, int]:
    h_bar = round(height / FACTOR) * FACTOR
    w_bar = round(width / FACTOR) * FACTOR
    if h_bar * w_bar > MAX_PIXELS:
        beta = math.sqrt((height * width) / MAX_PIXELS)
        h_bar = math.floor(height / beta / FACTOR) * FACTOR
        w_bar = math.floor(width / beta / FACTOR) * FACTOR
    elif h_bar * w_bar < MIN_PIXELS:
        beta = math.sqrt(MIN_PIXELS / (height * width))
        h_bar = math.ceil(height * beta / FACTOR) * FACTOR
        w_bar = math.ceil(width * beta / FACTOR) * FACTOR
    return w_bar, h_bar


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
            resized_w, resized_h = smart_resize(width, height)
            audit = normalize_boxes(parsed, resized_w, resized_h)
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
            "box_space": list(smart_resize(*gen["image_size"])),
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
