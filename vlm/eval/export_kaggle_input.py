"""Stage the mini-benchmark input for the remote 7B run on Kaggle (step 5).

HF Spaces became PRO-gated for Gradio apps (402 on create, 2026-08-14), so the
7B engine runs as a Kaggle GPU kernel instead: this script stages a private
Kaggle *dataset* holding exactly what the kernel needs - the same stride
sample the local benchmark uses, both prompt versions, and each image's pixel
dimensions (the kernel only generates; box normalization happens back here,
where the image dims must match what the adapter uses).

Usage (from vlm/):
    uv run python eval/export_kaggle_input.py            # stages 12 pages
    uv run python eval/export_kaggle_input.py --pages 16
Then:
    uv run --with kaggle kaggle datasets create -p eval/data/kaggle-7b-input
    (or `datasets version -p ... -m "msg"` for updates)

The staging dir lives under eval/data/ and is gitignored like all data.
"""

import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

VLM_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = VLM_DIR / "eval" / "data" / "lab-reports"
STAGE_DIR = VLM_DIR / "eval" / "data" / "kaggle-7b-input"
DATASET_ID = "yadavrana/sehat-sathi-vlm-bench-input"

spec = importlib.util.spec_from_file_location(
    "benchmark", VLM_DIR / "eval" / "benchmark.py")
_benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_benchmark)
select_pages = _benchmark.select_pages  # same stride sample, never a copy


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=12,
                    help="stride-sample size (must match the local benchmark)")
    args = ap.parse_args()

    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    (STAGE_DIR / "images").mkdir(parents=True)
    (STAGE_DIR / "prompts").mkdir()

    pages = []
    for entry in select_pages(args.pages):
        src = DATA_DIR / entry["file"]
        shutil.copy2(src, STAGE_DIR / "images" / entry["file"])
        with Image.open(src) as im:
            width, height = im.size
        pages.append({"file": entry["file"], "width": width, "height": height})
    (STAGE_DIR / "pages.json").write_text(
        json.dumps(pages, indent=2), encoding="utf-8")

    for p in sorted((VLM_DIR / "prompts").glob("extract_v*.md")):
        shutil.copy2(p, STAGE_DIR / "prompts" / p.name)

    (STAGE_DIR / "dataset-metadata.json").write_text(json.dumps({
        "title": "sehat-sathi-vlm-bench-input",
        "id": DATASET_ID,
        "licenses": [{"name": "other"}],
    }, indent=2), encoding="utf-8")

    print(f"staged {len(pages)} pages + "
          f"{len(list((STAGE_DIR / 'prompts').iterdir()))} prompts "
          f"-> {STAGE_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
