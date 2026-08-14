"""Engine-adapter helpers: the two jobs every runner does between the model
and the contract (PLAN.md §2-3). Shared so no runner can drift from them.

- relaxed_schema(): the contract schema as a generation grammar with the box
  range cap STRIPPED. A 0-1000 cap inside a grammar makes the model emit
  mangled coordinates instead of scaled ones ([248, 1000, 540, 102] when it
  wanted y=1026) - structure stays fully constrained, box values are left in
  the model's native (pixel) space for normalize_boxes() to rescale.
- normalize_boxes(): model pixel space -> contract space (0-1000, top-left
  origin), using the known image dimensions. Out-of-range coords are clamped
  but counted first; ordering problems are left as-is for validation to flag
  (never silently fixed). Returns the audit counts.

Convention caveat: prompt v1 *asks* for 0-1000 boxes but the models observed
so far (3B) emit pixel coords anyway, which is why the adapter assumes pixel
space - a convention that must be CONFIRMED per engine by overlaying one page
(PLAN.md §3) before that engine's adapter is trusted. An engine that actually
obeys the prompt would be silently mis-scaled here, so the audit reports
`suspect_normalized` whenever every box on a >1000px page already fits 0-1000:
eyeball those overlays before believing the boxes. Prompt v2 documents boxes
as native pixel space, so for v2 runs the adapter and prompt agree; the
per-engine overlay check still applies.
"""

import copy
import json
from pathlib import Path

SCHEMA_PATH = Path(__file__).parent / "schema.json"


def relaxed_schema() -> dict:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    grammar = copy.deepcopy(schema)
    grammar["$defs"]["box"]["items"].pop("maximum", None)
    return grammar


def normalize_boxes(doc: dict, width: int, height: int) -> dict:
    audit = {"boxes": 0, "out_of_range": 0, "unordered": 0, "suspect_normalized": 0}
    all_le_1000 = True
    for item in doc.get("items", []):
        box = item.get("box")
        if not (isinstance(box, list) and len(box) == 4 and
                all(isinstance(v, int) for v in box)):
            continue
        audit["boxes"] += 1
        all_le_1000 = all_le_1000 and all(v <= 1000 for v in box)
        if any(v < 0 for v in box) or box[0] > width or box[2] > width \
                or box[1] > height or box[3] > height:
            audit["out_of_range"] += 1
        x0, y0, x1, y1 = box
        scaled = [round(x0 * 1000 / width), round(y0 * 1000 / height),
                  round(x1 * 1000 / width), round(y1 * 1000 / height)]
        item["box"] = [max(0, min(1000, v)) for v in scaled]
        if item["box"][0] >= item["box"][2] or item["box"][1] >= item["box"][3]:
            audit["unordered"] += 1
    if audit["boxes"] and all_le_1000 and (width > 1000 or height > 1000):
        audit["suspect_normalized"] = audit["boxes"]
    return audit
