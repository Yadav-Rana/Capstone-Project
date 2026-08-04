# Process Worklog

> Append-only record of what was done, how, and why — raw material for fine-tuning
> decisions, the thesis write-up, and retracing steps. Newest entries at the bottom.
> Never rewrite old entries; correct them with a new dated entry.

## 2026-08-04 — test data acquired, VLM env, contract v1, prompt v1

### Test dataset research & acquisition
- Researched public sources for lab-report images. Selected:
  - **MedOCR-Vision** (HF `naazimsnh02/medocr-vision-dataset`, MIT) — 2,462 samples
    incl. 426 real Indian lab reports (from Kaggle "bajaj"/HackRx) + 1,000 handwritten
    prescriptions, each paired with ground-truth text. Downloaded all 3 parquets
    (~511 MB), byte-verified against HF file sizes.
  - **Illegible Medical Prescriptions** (Kaggle `mehaksingal/...`, MIT) — 129 JPGs,
    worst-case handwriting. Downloaded via Kaggle API (basic auth, `kaggle.json`).
- Rejected: Kaggle "bajaj" direct (went private — 403 for all; images survive inside
  MedOCR-Vision), HackRx 2.0 (social-media content, mislabeled in search results),
  `davanstrien/india-medical-ocr-test` (1878 archival docs), RJUA-MedDQA (Chinese).
- Kaggle new-style `KGAT_` token failed with scope error (`datasets.get` denied);
  legacy `kaggle.json` credentials worked. Token that was pasted in chat was revoked.
- All data under `vlm/eval/data/` — gitignored; the repo tracks sources in
  `vlm/PLAN.md` §6, never binaries. Commits: `a14ff21`, `209dea5`.

### Lab-report subset extraction
- Parquets carry no domain labels (paths anonymized to `train_00000.jpg`), so wrote
  `vlm/eval/extract_lab_reports.py`: classifies rows by ground-truth text — lab
  vocabulary + report-framing terms, billing terms as negative signal, min 400 chars.
- Result: **403/426 (95%) → `vlm/eval/data/lab-reports/`** (~110 MB) + `manifest.jsonl`
  pairing every image with its ground-truth text (that pairing = free benchmark labels).
- Classifier bug found en route: `ast\b` matched "Breakfast" — regex word boundaries
  matter for short lab abbreviations. Remainder (~23) look like hospital bills the
  source counted as lab reports; chose precision over recall.
- Spot-check (viewed images): genuinely Indian formats — Shree Diagnostic Centre
  (Kalyan) printed CBC, patient info pre-redacted; Sugam Hospitals form with
  technician-HANDWRITTEN values on a printed grid, repeat readings in columns,
  red-ink margin notes. The latter is exactly the §4a.1 handwriting case.

### Environment (first installs of the project)
- Python 3.12.10 present; installed `uv`; created `vlm/` venv via `uv sync`.
- `vlm/pyproject.toml` deps (pinned via `uv.lock`): pyarrow, pillow, jsonschema,
  requests. Data/eval tooling only — model runtimes still deferred to step 3.
- Commit: `05b8a77`.

### Contract v1 (VLM plan step 1 — done)
- `vlm/contract/schema.json` — JSON Schema 2020-12, strict (`additionalProperties:
  false` everywhere). Decisions: values are strings exactly as printed; box mandatory
  per item (hallucination gate), `[x0,y0,x1,y1]` ints normalized 0–1000, origin
  top-left, adapters convert per engine; names as printed (normalization = backend);
  `item_count_claimed` = model's own counting pass (mismatch is a signal, not a
  violation); engines cannot emit interpretation fields — no-diagnosis at schema level.
- `vlm/contract/validate.py` — schema + semantic gates (box ordering; only `note`
  items may lack value). Engines judged by this same function later.
- Fixtures hand-labeled by eye from real pages (no model): `shree-cbc-printed.json`
  (easy case), `sugam-handwritten-grid.json` (hard case: low confidences,
  `possible_handwriting`, note item, handwritten ref ranges). 4 invalid fixtures,
  one rule broken each. All pass/fail as intended. Commit: `f1add73`.

### Prompt v1 (VLM plan step 2 — done)
- `vlm/prompts/extract_v1.md` — sent verbatim by all engines (parity requires
  identical prompts). Two-pass count-then-extract; 9 hard rules incl. no-box-no-item,
  transcribe-never-normalize, never-guess-a-value ("a wrong number is worse than a
  missing one"), repeat readings → primary in value + all in raw_text + lower
  confidence, handwriting → low confidence + warning, no translation of Hindi text.
- Versioning discipline in `prompts/README.md`: benchmarked prompts are frozen;
  changes fork to v2. Structured-output enforcement is on top of the prompt, never
  instead. Commit: `e34d3e7`.

### Process changes (this entry onward)
- This worklog created; every work session appends here.
- New rule: no commit/push without explicit user approval — ask first.

### Next
- Step 3: install Ollama + `qwen2.5vl:3b` (~3 GB), run extract_v1 on 3–5 pages from
  `eval/data/lab-reports/`, validate against contract. Key unknown: does 3B emit
  usable bounding boxes?
