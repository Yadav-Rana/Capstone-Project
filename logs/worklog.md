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

## 2026-08-04 (later) — step 3: local 3B engine up, first real extractions

### Install (first model runtime; D-drive policy)
- New rule: installs go to D: to save C: space. Layout: `D:\installers\` (setup
  files), `D:\apps\Ollama\` (program, via installer `/DIR`), `D:\ai-models\ollama\`
  (model blobs via `OLLAMA_MODELS` user env var — data separated from app so
  upgrades never re-download models).
- Ollama 0.32.5 (installer 1.49 GB). Gotcha: installer auto-launches the server
  *without* the fresh env var → killed and restarted it so blobs land on D:.
  Verified: 3.2 GB on D:, 0 bytes in `C:\...\.ollama`.
- Pulled `qwen2.5vl:3b` (3.2 GB, ID fb90415cde1e).

### Runner + first failure
- `vlm/local/run_extract.py` — sends prompt+image to Ollama REST `/api/generate`,
  parses, validates via `contract/validate.py`, saves raw/parsed/meta per page to
  `eval/results/local-3b/`. Modes: plain | json | schema (Ollama structured output
  with contract schema as grammar).
- First run 400'd: prompt+image = 4,988 tokens > default 4,096 ctx. Fix:
  `num_ctx: 8192`.

### Results — 2 hand-labeled fixture pages, CPU-only (i5-12500H, 8 GB)
- **test_00003 (printed CBC, easy), plain mode, 898 s:** 25 items. All 7
  hand-labeled values transcribed exactly (9.10 / 3.19 / 27.20 / 85.30 / 10560 /
  87.7 / 370) — zero digit errors on printed text. Deviations: `[L]/[H]` flags
  leaked into `value`; full ref range crammed into `ref_low`; some values null with
  the number left in `raw_text`; section headers emitted as `lab_test` items;
  confidence flat 0.9 (no signal). `item_count_claimed` 28 vs 25 items — the
  completeness signal fires.
- **Boxes (the step-3 open question):** model emits **pixel-space coords, not
  normalized 0–1000**. Overlay (`test_00003.boxes.png`): correct rows at the top of
  the table, but row spacing ~half of real → downward drift, and only the name
  column is covered. Verdict: 3B boxes = coarse row pointers — good enough for the
  hallucination gate, not for precise UI highlighting (that claim moves to
  7B/Gemini, as planned).
- **test_00005 (handwritten grid, hard), plain, 474 s:** near-total failure — 1
  garbage item of 9 real rows, invented warning objects (`{text, bbox_2d}` instead
  of strings). Did self-report LOW_IMAGE_QUALITY. Confirms: handwriting is
  7B/Gemini + 4-gate territory; 3B is plumbing only.
- **test_00003, schema mode, 557 s:** grammar fixes *all structural* issues (types,
  required fields). Remaining failures are semantic only (null-value headers, one
  scrambled box). Key insight: the 0–1000 grammar cap **mangles** pixel coords
  (model wants y=1026, grammar forbids it → `[248, 1000, 540, 102]`). Decision:
  **schema mode for structure + adapter normalizes boxes from pixel space** (image
  dims are known); do NOT ask the model to normalize. `format: "json"` mode not
  tested — schema mode strictly dominates it for our use.
- Timing: 9–15 min/page on CPU → local 3B is a correctness rig, never a serving
  path. Real latency numbers come from ZeroGPU 7B + Gemini.

### Next
- Prompt v2 candidates (fork, don't edit v1): flags stay out of `value`; split ref
  ranges; headers are `note` or skipped; boxes documented as pixel-space.
- Step 4: mini-benchmark over 10–20 pages (manifest ground truth); then step 5
  (ZeroGPU 7B Space).

## 2026-08-08 — state verification + plan brought up to date (no code run)

### What happened
- Session resumed with stale notes; I claimed step 3 hadn't started. Wrong — HEAD is
  `fc49be1` (local 3B engine, first extractions). Verified against `git log` and disk
  before answering. **Rule for next time: after a context break, check the repo and
  the filesystem before asserting what is or isn't done.** Same mistake caused a
  needless 1.46 GB re-download of `OllamaSetup.exe` (installer was already in
  `D:\installers\`) — check for an existing install *first*.

### Install state (verified, not changed)
- Ollama client 0.32.6 at `D:\apps\Ollama\ollama.exe` (0.32.5 installed 08-04, since
  auto-updated). `OLLAMA_MODELS` = `D:\ai-models\ollama` (User env), 6 blobs / 2.98 GB
  on D:. C: still clean of model data. D-drive layout holding as intended.
- **Known issue:** `ollama app` (tray) is running but the API is not listening —
  `GET 127.0.0.1:11434/api/tags` refuses the connection and `ollama list` times out.
  Must be resolved before any step-4 run: kill `ollama app`, restart the server, and
  confirm it inherited `OLLAMA_MODELS` (a server started without it re-downloads to
  C:). Suspect the stale process from the 08-04 kill/restart dance.

### Doc updates (`vlm/PLAN.md`)
- Header: dead "nothing is installed yet" framing → status line (steps 1–3 done,
  step 4 next) + pointer to this log.
- §2: box convention written up properly — contract stores normalized 0–1000, models
  return whatever they want (3B returns pixels), so **normalization is an adapter job,
  never a model instruction**; a grammar that caps boxes at 1000 mangles coordinates
  instead of scaling them.
- §3: added that every engine adapter owns box normalization, and that each new
  engine's convention gets confirmed the same cheap way — one page, overlay, look.
- §5: dropped the obsolete no-installs rule; added the Ollama tray-vs-server gotcha.
  Step 4 made concrete: score name+value pairs against `manifest.jsonl`, **not** boxes
  (3B boxes are too coarse to score — audited as present/plausible only), carry the
  count-mismatch signal, expect an unattended multi-hour run. Prompt v2 queued *after*
  the v1 baseline so there's something to beat.
- §7: closed the sample-pages question — the 403-page MedOCR subset ships its own
  ground truth, so it became the benchmark set and step 3 didn't wait on the owner's
  reports (those stay gold fixtures, no longer a blocker). Two new questions opened by
  step-3 results: is `confidence` signal or noise (3B returned flat 0.9 on every item
  — currently dead weight in the §4a.1 gates), and does handwriting clear at 7B or
  need a different route entirely (human confirm / ask for a better photo).

### Next
- Unchanged: restart Ollama server, then step 4 (mini-benchmark), then step 5.

## 2026-08-08 (later) — Ollama server restored; box overlays made repeatable

### Ollama fixed
- Killed the stale `ollama app` tray process (PID 19532), started `ollama serve`
  directly (background) with `OLLAMA_MODELS=D:\ai-models\ollama`. `/api/tags` now
  answers and lists `qwen2.5vl:3b` — which itself proves the server is reading the
  D: blob store (a server on the default C: dir would list nothing). No re-download.

### The missing test_00005 boxes image — explained, then fixed
- Not intentional, but not a bug either: **overlay generation was never part of the
  pipeline.** `run_extract.py` doesn't draw boxes; `test_00003.boxes.png` was a
  one-off snippet in the 08-04 session (and was never committed). 00005 got no
  overlay because its extraction was a near-total failure (1 item) and the box-drift
  question had already been answered on 00003.
- Fix: `vlm/eval/overlay_boxes.py` — reusable overlay tool. Finds the source image
  by stem, draws item boxes in pixel space, clamps to the image, and paints any
  clamped/degenerate box **red** with a console warning (so scrambled coords are
  visible, not silently cropped). Regenerated overlays for all three results as
  `<stem>.<mode>.boxes.png`; the script flagged the known scrambled Monocytes box
  in schema mode on its own.
- **test_00005 overlay verdict:** the single item (`BASOPES / 0.2`) transcribes real
  text — "Basopis 0.2" is handwritten at the very *bottom* of the page — but its box
  [317, 456, 980, 480] lands on the HAEMATOLOGY-Hb row near the *top*. So on
  handwriting the 3B box is not even a coarse pointer; it's wrong. (`kind:
  "medication"` is also wrong — it's a differential-count row.) Reinforces the
  step-3 verdict: 3B on handwriting fails on content *and* localization; the
  no-box-no-item gate only helps if the box is at least roughly honest, which here
  it isn't.

### Next
- Step 4 mini-benchmark (name+value scoring vs `manifest.jsonl`) — server is now up,
  nothing blocking.

### Also: vlm/README.md (getting-started)
- Fresh-machine path through steps 1–3: uv env, Ollama D-drive install + the
  tray-vs-server gotcha, benchmark data rebuild (data is gitignored — newcomers
  re-download the MedOCR parquets and run `extract_lab_reports.py`), extraction
  modes, box overlays, fixture suite. Deep rationale stays in PLAN.md/worklog;
  README is only the "make it run" path. Commands verified before documenting
  (caught one: `validate.py` runs the whole fixture suite, takes no file args).
