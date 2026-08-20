"""The extraction contract, as the backend enforces it.

VENDORED from vlm/contract/ (validate.py + adapter.py + schema.json) because
the Docker build context is backend/ only and components stay independently
deployable. The source of truth is vlm/contract/ - the contract is versioned
(contract_version "1.0" is a schema const) and frozen; if vlm/ ever cuts a
2.0, re-vendor deliberately. Logic here must stay byte-for-byte equivalent:
engines were benchmarked against exactly these rules (vlm/PLAN.md steps 4-6),
and a drifted copy would grade production output by a different referee.
"""

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA = json.loads((Path(__file__).parent / "schema.json").read_text(encoding="utf-8"))
CONTRACT_VERSION = SCHEMA["properties"]["contract_version"]["const"]
_validator = Draft202012Validator(SCHEMA)


def _evidence(s: str) -> str:
    """Comparison form for the evidence gate: lowercase, alphanumerics and
    decimal points only - spacing/hyphen/flag differences don't matter,
    digits do."""
    return re.sub(r"[^a-z0-9.]", "", s.lower())


def semantic_errors(doc: dict) -> list[str]:
    """Contract rules beyond JSON Schema's reach. Defensive about shape -
    these run even when the schema already rejected the document."""
    errors = []
    items = doc.get("items")
    for i, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict):
            continue  # the schema already rejects non-object items
        box = item.get("box")
        if (isinstance(box, list) and len(box) == 4
                and all(isinstance(v, (int, float)) for v in box)):
            x0, y0, x1, y1 = box
            if not (x1 > x0 and y1 > y0):
                errors.append(f"items[{i}].box not ordered (x1>x0, y1>y0): {box}")
        # Text fields must carry information: at least one letter or digit.
        for field in ("name", "raw_text"):
            s = item.get(field)
            if isinstance(s, str) and not any(c.isalnum() for c in s):
                errors.append(f"items[{i}].{field} {s!r} carries no information "
                              "(no letter or digit)")
        value = item.get("value")
        if item.get("kind") != "note" and (
                value is None or not any(c.isalnum() for c in str(value))):
            errors.append(f"items[{i}]: value {value!r} but kind={item.get('kind')!r} "
                          "(only notes may lack a value; blank/placeholder is lacking)")
        # Evidence gate: the value must literally appear in its raw_text
        # (modulo spacing/case/punctuation) - the hallucination stop.
        raw_text = item.get("raw_text")
        if isinstance(value, str) and isinstance(raw_text, str):
            v = _evidence(value)
            if v and v not in _evidence(raw_text):
                errors.append(f"items[{i}]: value {value!r} does not appear in "
                              f"raw_text {raw_text!r} (evidence gate)")
    return errors


def validate(doc: dict) -> list[str]:
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
              for e in _validator.iter_errors(doc)]
    return errors + semantic_errors(doc)


def normalize_boxes(doc: dict, width: int, height: int) -> dict:
    """Model box space -> contract space (0-1000, top-left origin), mutating
    doc in place. Out-of-range coords are clamped but counted first; ordering
    problems are left for validate() to flag (never silently fixed). Returns
    the audit counts. Engines that emit 0-1000 natively (Gemini) pass
    width=height=1000."""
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
