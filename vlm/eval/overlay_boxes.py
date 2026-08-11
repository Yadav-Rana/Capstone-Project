"""Draw a result's item boxes onto its source image for eyeball auditing.

Usage (from vlm/):
    uv run python eval/overlay_boxes.py eval/results/bench-3b-v1/test_00005.json [more results...]
    uv run python eval/overlay_boxes.py --space pixel eval/results/local-3b/test_00005.plain.json

For each result JSON, finds the source image in eval/data/lab-reports/ by stem
(test_00005.plain.json -> test_00005.jpg) and writes <stem>[.<mode>].boxes.png
next to the result.

Stored result JSONs are adapter-normalized to contract space (0-1000 of page
width/height - see PLAN.md §2), so boxes are scaled to the image by default.
Results written before the adapter existed (the step-3 local-3b runs) hold raw
pixel coords - overlay those with --space pixel. Either way, coordinates are
clamped to the image, and any box that had to be clamped or is degenerate
(x0>=x1 or y0>=y1) is drawn in red instead of green so scrambled coordinates
are visible instead of silently cropped.
"""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

VLM_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = VLM_DIR / "eval" / "data" / "lab-reports"


def overlay(result_path: Path, space: str) -> Path | None:
    stem = result_path.name.split(".")[0]  # test_00005.plain.json -> test_00005
    image_path = DATA_DIR / f"{stem}.jpg"
    if not image_path.exists():
        print(f"SKIP {result_path.name}: no source image {image_path}")
        return None

    data = json.loads(result_path.read_text(encoding="utf-8"))
    items = data.get("items", [])
    img = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(img)
    w, h = img.size

    for i, item in enumerate(items):
        box = item.get("box")
        if not (isinstance(box, list) and len(box) == 4):
            print(f"  item {i} ({item.get('name')!r}): unusable box {box!r}")
            continue
        x0, y0, x1, y1 = box
        if space == "contract":  # 0-1000 of page width/height -> pixels
            x0, x1 = round(x0 * w / 1000), round(x1 * w / 1000)
            y0, y1 = round(y0 * h / 1000), round(y1 * h / 1000)
        cx0, cy0 = max(0, min(x0, w - 1)), max(0, min(y0, h - 1))
        cx1, cy1 = max(0, min(x1, w - 1)), max(0, min(y1, h - 1))
        bad = (cx0, cy0, cx1, cy1) != (x0, y0, x1, y1) or cx0 >= cx1 or cy0 >= cy1
        color = "red" if bad else "lime"
        if cx0 >= cx1 or cy0 >= cy1:  # degenerate: mark the spot with a small cross
            draw.line([(cx0 - 8, cy0), (cx0 + 8, cy0)], fill=color, width=3)
            draw.line([(cx0, cy0 - 8), (cx0, cy0 + 8)], fill=color, width=3)
        else:
            draw.rectangle([cx0, cy0, cx1, cy1], outline=color, width=3)
        label = str(item.get("name") or item.get("kind") or i)
        draw.text((cx0 + 3, max(0, cy0 - 14)), label, fill=color)
        if bad:
            print(f"  item {i} ({label!r}): box {item['box']} outside/degenerate "
                  f"for {w}x{h} ({space} space)")

    out = result_path.with_name(result_path.name.replace(".json", ".boxes.png"))
    img.save(out)
    print(f"  -> {out.name} ({len(items)} items, image {w}x{h}, {space} space)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+", type=Path)
    ap.add_argument("--space", choices=["contract", "pixel"], default="contract",
                    help="coordinate space of the stored boxes: contract "
                         "(0-1000, anything adapter-normalized - the default) "
                         "or pixel (pre-adapter step-3 results)")
    args = ap.parse_args()
    for p in args.results:
        if not p.exists():
            print(f"SKIP {p} (not found)")
            continue
        print(f"--- {p.name}")
        overlay(p, args.space)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
