"""Validate the extraction contract and its fixtures.

Every fixture in fixtures/valid/ must pass; every fixture in
fixtures/invalid/ must fail. Beyond JSON Schema, semantic rules the
schema language can't express are enforced here - engines get judged
by this same function later, so it IS part of the contract.

Schema and semantic errors are always BOTH reported (never one masking
the other): a benchmark page costs ~15 min of CPU, so every error class
must surface in a single run.

Run:  uv run python contract/validate.py   (from vlm/)
Exit code 0 = contract holds; 1 = something is off.
"""

import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).parent
SCHEMA = json.loads((HERE / "schema.json").read_text(encoding="utf-8"))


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
        # A whitespace/punctuation-only name or raw_text is a grammar-forced
        # placeholder, not data - an unnameable or evidence-free item has no
        # place in a medical record.
        for field in ("name", "raw_text"):
            s = item.get(field)
            if isinstance(s, str) and not any(c.isalnum() for c in s):
                errors.append(f"items[{i}].{field} {s!r} carries no information "
                              "(no letter or digit)")
        value = item.get("value")
        # A value must carry information: at least one letter or digit. This
        # rejects null, blank, and placeholder values ("-", "--", ".") alike -
        # a placeholder means the engine did not read a result, and emitting
        # one as if it were data is worse than omitting the item.
        if item.get("kind") != "note" and (
                value is None or not any(c.isalnum() for c in str(value))):
            errors.append(f"items[{i}]: value {value!r} but kind={item.get('kind')!r} "
                          "(only notes may lack a value; blank/placeholder is lacking)")
        # Evidence gate: raw_text is the printed evidence for the item, so the
        # value must literally appear in it (modulo spacing/case/punctuation).
        # A value its own evidence doesn't contain is unsupported - the exact
        # hallucination this contract exists to stop.
        raw_text = item.get("raw_text")
        if isinstance(value, str) and isinstance(raw_text, str):
            v = _evidence(value)
            if v and v not in _evidence(raw_text):
                errors.append(f"items[{i}]: value {value!r} does not appear in "
                              f"raw_text {raw_text!r} (evidence gate)")
    return errors


def validate(doc: dict) -> list[str]:
    validator = Draft202012Validator(SCHEMA)
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
              for e in validator.iter_errors(doc)]
    return errors + semantic_errors(doc)


def main() -> None:
    Draft202012Validator.check_schema(SCHEMA)
    failed = False
    for fixture in sorted((HERE / "fixtures" / "valid").glob("*.json")):
        errors = validate(json.loads(fixture.read_text(encoding="utf-8")))
        if errors:
            failed = True
            print(f"FAIL  valid/{fixture.name} should pass but got:")
            for e in errors:
                print(f"      - {e}")
        else:
            print(f"ok    valid/{fixture.name}")
    for fixture in sorted((HERE / "fixtures" / "invalid").glob("*.json")):
        errors = validate(json.loads(fixture.read_text(encoding="utf-8")))
        if errors:
            print(f"ok    invalid/{fixture.name} rejected: {errors[0]}")
        else:
            failed = True
            print(f"FAIL  invalid/{fixture.name} should be rejected but passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
