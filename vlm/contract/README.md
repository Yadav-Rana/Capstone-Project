# Extraction Contract v1

`schema.json` is the single shape every engine (Gemini / local 3B / ZeroGPU 7B) must return per page. `validate.py` enforces it plus the semantic rules JSON Schema can't express (box ordering; only `note` items may lack a value) — engines are judged by the same function, so it is part of the contract.

Run: `uv run python contract/validate.py` (from `vlm/`).

## Decisions baked in

- **Values are strings**, exactly as printed ("9.10", never 9.1). Flags like `[L]`/`[H]` live in `raw_text`.
- **No box, no item** — the hallucination gate. Boxes are `[x0, y0, x1, y1]`, integers normalized 0–1000 to page width/height, origin top-left; adapters convert from each engine's native coords.
- **Names as printed** — cross-lab normalization is backend work, never the engine's.
- **`item_count_claimed`** is the model's own counting pass; a mismatch with `items.length` is a completeness signal, not a schema violation.
- **`additionalProperties: false` everywhere** — engines can't invent fields (see `invalid/extra-field.json`: an "interpretation" field is rejected by design; the system never diagnoses).

## Fixtures

Hand-labeled by eye from real pages in `eval/data/lab-reports/` (no model involved); boxes approximate:

- `valid/shree-cbc-printed.json` — from `test_00003.jpg`: Shree Diagnostic Centre (Kalyan), clean printed computerised CBC, patient info pre-redacted. The easy case.
- `valid/sugam-handwritten-grid.json` — from `test_00005.jpg`: Sugam Hospitals, technician-handwritten values on a printed grid, multiple readings per row, red-ink margin notes. The hard case: low confidences, `possible_handwriting` warning, a `note` item, handwritten ref ranges.
- `invalid/*` — each violates exactly one rule: missing box, numeric value, extra field, inverted box.
