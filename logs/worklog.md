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

## 2026-08-08 (later) — step 4: benchmark tooling built, 12-page run launched

### Runner — `eval/benchmark.py`
- Stride-samples N pages (default 12, index `i*403//N`) from `manifest.jsonl` so
  the sample spans the whole set and every invocation agrees on scope; resumable
  (skips pages with existing results). Output: `eval/results/bench-3b-v1/`.
- Per page it does what the production LocalEngine adapter will do: schema-mode
  generation with the box range cap stripped from the grammar (per PLAN §2 — a
  0–1000 cap mangles pixel coords), then adapter-normalizes boxes to contract
  space using known image dims (clamping counted, ordering problems left for
  validation to flag — never silently fixed), then validates against the
  unrelaxed contract.

### Scorer — `eval/score_benchmark.py` (no model, re-runnable free)
- GT is flat transcription text in three layouts (markdown pipe tables, columnar
  wide-space, `name: value` prose) → unified chunk-walk miner: split on
  `2+ spaces or |`, pair value-like chunks with up to 2 preceding name chunks
  (columnar reports interpose a method column). Guards are all generic:
  range-shaped cells are ref ranges not results; `<`/`>` chunks are ref bounds;
  names can't contain multi-digit runs (dates/IDs); bare integers ≥7 digits are
  IDs never measurements; metadata/credential/day-of-week stoplists. Nothing is
  keyed to any specific page or test — the rules must hold for real documents.
- Iterated the miner against 12 sampled GTs by eyeball until junk pairs were
  gone. One real bug caught: header-word check on the nearest name chunk used
  *intersection*, silently dropping every name with a "(… Method)" suffix
  (killed 8/12 rows on train_01859); fixed to subset-only ("pure header").
- Metrics: value/name/pair grounding (hallucination check — is each extracted
  value actually printed in the GT, digit-boundary + comma/trailing-zero aware),
  mined-pair recall, GT-decimal coverage (incl. ref_low/ref_high), flag-leak
  count ([L]/[H] in `value` is a *format deviation*, scored separately so it
  doesn't masquerade as hallucination), count_claimed vs items, contract
  validity, timing. Report → `report.json`.
- Validated end-to-end against the hand-audited step-3 page (test_00003 schema
  result): 21/21 values grounded (matches the manual zero-digit-error finding),
  10 flag leaks, 21/21 pair recall, count 37-vs-25 signal fires. Scorer agrees
  with the human audit — trusted as baseline instrument.

### Run
- 12-page run launched in background (~2–3 h on CPU). Results reviewed as they
  land; scoring after completion. Nothing committed — user reviews first.

### Findings while the run was in flight (pages 1–5)
- **Zero hallucinated values so far.** Every non-blank value the 3B emitted is
  literally present in the ground-truth text (digit-boundary checked). The
  failure modes are omission, formatting, and misclassification — not invention.
  That is the important result for the §4a.1 gates.
- **Contract hole found and closed:** train_00401 returned all 26 test names with
  `value: ""` (empty string, not null) — the model listed the table's left column
  and skipped every reading. `validate.py` only rejected *null* values, so a page
  with zero actual data passed the contract. Fixed: non-note items now require a
  non-blank value; new fixture `contract/fixtures/invalid/empty-value.json` locks
  it in (suite now 2 valid + 5 invalid, all behaving). Scorer re-validates stored
  docs with the *current* validator, so contract fixes apply retroactively without
  re-running the model.
- Scorer bugs caught by eyeballing real output, both fixed: values carrying a
  unit ("0.23 mg/dL") failed exact canonicalization → grounding read 0/26 on a
  page that was actually fine (now a unit tail with no digits collapses, while
  ranges like "4.4 - 5.2" are preserved); and decimal coverage ignored numbers
  captured in ref_low/ref_high, understating coverage badly (34/34 not 19/34 on
  the audited page). Unit-in-value is now its own tracked deviation
  (`value_unit_leak_rate`), like flag leaks — a format problem, never scored as
  a hallucination.
- Per-page: 00002 clean (2/2, VALID); 00188 24/24 grounded, 24/24 recall, fails
  only on 2 null-value section headers; 00401 value blackout (above); 00602
  perfect (7/7, 6/6, 18/18 decimals, VALID); 00764 13/13 grounded + 13/13 recall,
  same 2-header failure.

## 2026-08-09 — step 4 continued: server restart gotcha recurred, runner hardened

### Ollama died with the session; auto-restart came back mis-configured
- The `ollama serve` started in-session was reaped when the session ended, which
  killed benchmark pages 6–8 mid-flight (`RemoteDisconnected`, then connection
  refused). Something then auto-started the tray + server again — and
  `/api/tags` answered **with an empty model list**, i.e. a server running
  without `OLLAMA_MODELS` pointed at the default C: store. This is exactly the
  failure the PLAN §5 note predicts; the empty list is the tell (had anything
  pulled a model at that point it would have re-downloaded ~3 GB to C:).
- Fix: killed both processes, restarted `ollama serve` **detached** (not tied to
  a tool call) with `OLLAMA_MODELS=D:\ai-models\ollama`; `/api/tags` then listed
  `qwen2.5vl:3b`. Lesson recorded: long runs need the server started detached,
  and a model-list check — not just a ping — as the health gate.
- `benchmark.py` hardened: `post_with_retry()` retries a page up to 3 times,
  waiting (up to ~60 s, polling `/api/tags`) for the server to come back. A
  restarted server now costs a retry instead of a lost page. Pages 6–8 left no
  meta files, so the resumable runner re-queued them automatically.

### Step 4 baseline complete — 12/12 pages, bench-3b-v1
Total ~1 h 50 m of model time (304–928 s per page, mean 511 s / 8.5 min).

**Outcomes:** 3 pages contract-valid, 7 schema-fail, 2 parse-fail.

**The headline (and the reason this baseline is worth having):**
`value_grounded_rate = 1.00` — **across 138 extracted items, every value the
model emitted is literally printed on the page.** Digit-boundary checked against
ground truth. The 3B engine does not invent numbers. Its failures are omission,
formatting, and misclassification — a very different risk profile, and the one
the §4a.1 gates are designed for.

**But it omits massively:** `items_with_a_value_rate = 0.61` — 39 % of items
carry no usable value at all, and mined-pair recall is 0.60. Two pages
(train_00401, train_01231) produced the *entire left column of the table* with
no readings whatsoever.

**Two contract holes found by real output, both now closed with fixtures:**
1. `value: ""` — 26 items on train_00401, all empty. The validator only checked
   for null, so a page with zero data passed. → `invalid/empty-value.json`.
2. `value: "-"` — all 17 items on train_01231, placeholder dashes instead of
   the numbers actually printed (20, 36, 4.1 …). Worse, my scorer *counted
   dashes as grounded* (a bare `-` matches inside hyphenated words), so the page
   scored a perfect 10/10 while the model had read nothing. Rule is now generic:
   **a value must contain at least one letter or digit**; punctuation-only is
   never a value and never "found in text". → `invalid/placeholder-value.json`.
   Lesson: a metric that can't distinguish "read nothing" from "read correctly"
   is worse than no metric. Caught only by reading actual output, not by tests.

**Failure modes seen (classified automatically now, generic signals only):**
- `repetition_loop_then_context_exhausted` ×2 (train_01042, train_01467): the
  model loops one item ("Photometric clotting assay", "(Calculated)") until it
  fills the context, then gets cut off mid-string. Both stopped at **exactly**
  `eval_count 3204` — that's the ceiling: `num_ctx` 8192 minus ~4990 for
  prompt+image. Candidates for next iteration: larger `num_ctx`, a repetition
  penalty, and treating truncation as retry-worthy.
- Section headers as `lab_test` with no value: the single most common contract
  failure (5 of 7 schema-fails). Already queued for prompt v2.
- Flags leak into `value` (6 %), units leak into `value` (12 %) — both tracked
  as their own deviation rates, never as hallucination.
- `kind` is unreliable: lab tests routinely labelled `medication`.
- Boxes: **26/26 pages' worth of boxes normalized in-range and correctly
  ordered** after the adapter step — 0 out-of-range, 0 unordered across all 138
  items. Pixel→contract normalization in the adapter is working.

### Process change (user, 2026-08-09)
- Runs are now **2–3 pages, not 12** — a 12-page pass costs ~2 h of wall clock.
  `benchmark.py --limit` now caps how many pages actually *run* per invocation
  (default 3) while `--pages` still fixes which pages are in the sample;
  completed pages are skipped and don't consume the budget, so coverage extends
  incrementally by re-running the same command. `score_benchmark.py` no longer
  needs the sample size — by default it scores every result present in the
  directory, so scoring stays correct however many pages have been run.

## 2026-08-11 — Foundation quality review before prompt v2

Full review pass over `vlm/` (every core artifact read end to end, plus a
multi-agent adversarial review over the module) before starting prompt v2.
Verdict: contract, scorer, and process discipline are sound; two real
inconsistencies found and fixed, both of the "predates a later finding" kind.

**Found & fixed:**
1. `local/run_extract.py --mode schema` still passed the **unrelaxed** contract
   schema as the Ollama grammar — the exact box-cap-mangles-coordinates mistake
   the project itself documented (PLAN §2), and the README said "use it". It
   also validated raw pixel-space boxes against the 0–1000 contract with no
   adapter step, so a perfect extraction on a >1000 px page failed validation.
2. `eval/overlay_boxes.py` drew boxes **as-is in pixel space**, but stored
   result JSONs are adapter-normalized to contract space — overlays of any
   bench-3b-v1 result would have rendered as a tiny box in the top-left corner.
   Latent because overlays had only ever been run on pre-adapter step-3 results.

**Fix shape:** new `contract/adapter.py` — `relaxed_schema()` +
`normalize_boxes()` extracted from `benchmark.py` and now shared by both
runners, so no runner can drift from the adapter convention again.
`overlay_boxes.py` defaults to contract space (verified visually against
train_00002: boxes land on the right page region) with `--space pixel` for the
legacy step-3 results. `run_extract.py` meta now records `box_audit`.
Docs refreshed: README current-as-of step 4 (benchmark + scorer sections,
baseline numbers, status table), PLAN §5 step 4 marked done with numbers.

Verified: fixture suite 8/8, all modules import, `benchmark.py` no-ops cleanly
on the completed sample, overlay eyeballed.

**Review notes (no action needed):** `kind: note` items may carry placeholder
values (gate only fires for non-notes — harmless); duplicate items are a scorer
signal (`duplicate_item_ratio`), deliberately not a contract violation.

Next per plan: prompt v2 (fork `extract_v1.md` — section headers → note/skip,
flag+unit leaks, ref-range splitting), plus a `num_ctx`/repetition-penalty
experiment on the two loop pages. Then step 5 (ZeroGPU 7B Space). DB explicitly
deferred until after these.

### Adversarial review findings (same day) — 10 confirmed, all fixed
The multi-agent review (35 agents, every finding independently verified)
returned 10 confirmed findings on top of the morning's pass. All fixed:

1. **Box-convention contradiction** (worst find): prompt v1 *asks* for 0-1000
   boxes while the adapter assumes pixels — an engine that obeys the prompt
   (7B/Gemini may) would be silently mis-scaled and still validate. Adapter now
   reports `suspect_normalized` in the audit when every box on a >1000px page
   already fits 0-1000, and documents the per-engine confirm-by-overlay rule.
   Root fix lands in prompt v2 (boxes documented native-space).
2. `validate()` short-circuited `errors or semantic_errors` — any schema error
   hid all semantic errors (each hidden class = one wasted 15-min re-run). Now
   both lists always concatenate; semantic checks hardened against bad shapes.
3. Contract holes: whitespace-only `name`/`raw_text` passed (minLength counts
   a space). New rule: text fields need at least one letter/digit.
4. **Evidence gate added**: a non-note value must appear in its own `raw_text`
   (normalized: case/space/punctuation-insensitive, digits exact) — a value its
   evidence doesn't contain is unsupported by construction. Two new fixtures
   (blank-name, value-not-in-raw-text); suite now 2 valid + 8 invalid.
5. `--redo` parse-fail left the previous run's `<stem>.json` for the scorer to
   score as current — both runners now delete the stale doc.
6. Resume treated parse-failed pages as done forever, silently: runner now
   warns which "done" pages have no parseable result and says to `--redo`.
7. Scorer: trailing-zero tolerance let `5.00` match `500` and `45` match `450`
   (hallucination-masking) — zero-padding now only allowed across a decimal
   point. `canon_value` `%g` float round-trip collided ≥7-sig-digit values and
   lakh counts (`1,97,000` → `1.5e+06`-style) — replaced with string-only
   normalization. Colon-layout ranges (`PCV : 36 - 46`) were mined as
   result pairs — range continuation after the value now skips the pair.
8. `--pages` beyond the manifest length duplicated rows and double-counted the
   aggregate — stride size clamped in both runner and scorer.

**Re-scored the 12-page baseline with the honest metrics: aggregate unchanged**
(grounded 1.00, value rate 0.609, recall 0.595, decimal coverage 0.727; same 3
contract-valid pages). The metric bugs were real but never fired on this data —
the zero-hallucination headline survives stricter checking, and the new
evidence gate passes retroactively on every previously-valid page.
Verified: fixture suite 10/10, unit checks on every fixed function, scorer
re-run clean.

## 2026-08-14 — step 4b: prompt v2 forked, num_ctx deconfound, scorer honesty fixes

Work ran 08-11 → 08-14 (long CPU runs, one Ollama crash in between). Three
strands: an honest-scorer fix pass, the v2 prompt fork with its plumbing, and
the repetition-loop experiment the plan queued.

**Scorer honesty (found in self-review, before any v2 numbers existed):**
1. `kind: note` items with a null value were counted as `missing_value` even
   though that is exactly what the contract prescribes. New `note_items`
   counter (per-page + aggregate `note_item_rate`) — visible, so a model that
   dodges metrics by flooding notes is detectable, not rewarded.
2. **Denominator bug**: parse-failed pages early-returned before their
   ground-truth decimals were counted, silently inflating decimal coverage.
   `gt_decimals` now counted at row init. v1 baseline re-scored: dec-cov
   honestly drops 0.727 → **0.652**; every other number unchanged.

**Prompt v2** (`prompts/extract_v2.md`; v1 stays frozen): adds a "what counts
as an item" section (the four kinds defined + an explicit NOT-items list:
headers, patient/doctor info, column headers, specimen lines, footers — "do
not transcribe the page line by line"), value-holds-nothing-else with a worked
example, ref-range splitting incl. one-sided, null-never-`""`, and boxes
documented as **native pixel space** (closing the v1 box-convention
contradiction from the 08-11 review). Plumbing: `--prompt v1|v2` on both
runners (results to `bench-3b-<prompt>/`, filenames `<page>.<prompt>.<mode>`),
`--num-ctx`/`--repeat-penalty` on `run_extract.py`, prompt + options recorded
in every meta.

**Loop-page experiment (train_01042, the worst repetition-loop page):**

| run | outcome |
|---|---|
| v1 + 8192 | repetition loop, ctx exhausted, parse-fail |
| v1 + 16384 | **still loops** — 11,396 tokens / 1791.6 s, parse-fail, page transcribed line-by-line as empty-value items |
| v2 + 16384 | **clean** — 4 items, 506 tokens, 394 s; PT 12.3 / MNPT 12.1 / INR 1.02 all match GT |

→ the loop is caused by v1's missing item-definition, not by context size.
The model never converges because every line qualifies as an item. v2's
negative list is the fix; `num_ctx` alone fixes nothing.

**But v2 is a format regression on 3B everywhere else.** 3-page bench
(same pages as v1): mined-pair recall **0.409 vs 0.591**, unit leaked into
value on **0.95** of valued items (v1 ≈ 0.08), 0/3 contract-valid,
train_00188 (v1's best page) lost all 18 items to the evidence gate. Per the
agreed decision rule (v2 must beat v1 by more than a few points) this reads:
**stop tuning 3B, carry the v2 learnings to the 7B Space (step 5)**.

In flight: v2+16384 confirmation runs on the second loop page (train_01467)
and the truncated train_00401, plus a re-run of the train_01467 v1 control
that died when Ollama crashed mid-generation on 08-11. Results land in the
next entry.

Verified: fixture suite 10/10, note-item unit test, both runners compile and
resume clean, v1 re-score changes only the two corrected metrics.

## 2026-08-14 (later) — step 4b closed: v2+16k wins; verdict flipped by a deconfound

The in-flight confirmation runs landed, plus one more experiment the results
forced. Timeline: the train_01467 v1+16k control had died on 08-11 because
**Ollama crashed mid-generation** and was later relaunched by the desktop app
*without* `OLLAMA_MODELS` (server up, zero models — the README gotcha, third
occurrence). Restarted properly, re-ran everything.

**Confirmation runs (both loop pages, same 16384 ctx, only the prompt differs):**

| page | v1+16k | v2+16k |
|---|---|---|
| train_01042 | loops to parse-fail, 11,396 tokens | 4 clean items, values exact |
| train_01467 | converges but 45/45 items are empty-value line-transcriptions — **zero values** | **all 15 tests, 15/15 values exact vs GT**, 1,930 tokens |
| train_00401 | (truncated at 8192 under both prompts) | completes, 27 items, 19/19 values exact |

→ v1's failure mode is fully explained by its missing item definition. More
context never fixes it; the v2 prompt does, on every page tried.

**The deconfound that flipped the verdict:** train_00401 completing at 16k
exposed that the v2 bench regression (recall 0.409, logged this morning) was
measured at 8192 — where v2's *longer prompt* starves the output budget and
dense pages truncate mid-JSON. That's a confound, not a prompt property.
Added `--num-ctx` to `benchmark.py` (per-config results dirs,
`bench-3b-<prompt>-ctx<N>k`) and re-ran the same 3 stride pages at v2+16k:

| metric (3 stride pages) | v1@8192 | v2@8192 | **v2@16384** |
|---|---|---|---|
| mined_pair_recall | 0.591 | 0.409 | **0.818** |
| gt_decimal_coverage | — | — | 0.792 |
| value_grounded_rate | 1.00 | — | 0.974 |
| value_unit_leak_rate | ~0.08 | 0.95 | 0.487 |
| contract-valid pages | 1/3 | 0/3 | 0/3 |

**Verdict:** v2+16k is the better config on 3B by a wide margin — the decision
rule's "a few points" bar is cleared at +23 recall points — and it eliminates
the catastrophic failure mode entirely. What 3B still cannot do is *format
discipline*: units leak into value on ~half the items, `kind` collapses to
`medication`, ranges sit unsplit in `ref_low`, dense pages sprout junk
empty-value header items (31 on train_00401 — the NOT-items list is read as
"transcribe headers with empty values", the exact opposite of intent), and one
hallucination candidate appeared (PCV "29.8%" on train_00188, val-grounded
1.00 → 0.974). 0 contract-valid pages under v2. That's model capacity, not
prompt fixable — exactly the step-5 question. **Config carried to 7B: prompt
v2 + num_ctx 16384.**

Loose ends, on record: (a) v2@16k bench covers 3 of 12 stride pages — extend
with plain `benchmark.py --prompt v2 --num-ctx 16384` invocations when CPU
time is cheap; (b) train_00401 emitted 27 items in the standalone runner but
50 in the bench run at identical config+temperature 0 — Ollama generation is
not bit-reproducible across server restarts; treat single-page numbers as
indicative, aggregates as the signal; (c) a possible v3 (= v1's terse format
section + v2's item definition) might recover v1's cleanliness on dense pages
— deliberately NOT run on 3B; if 7B shows the same unit-leak pattern, test it
there.

Everything committed as work landed (user authorized commit-as-you-go
2026-08-14): dd8b8ca scorer honesty, f2c657b prompt v2 + plumbing, 0328d4f v2
bench + deconfound results, 97b98f5 confirmation runs + benchmark --num-ctx,
5aaa9df v1 control, 02e2a8d v2@16k deconfound bench. Not pushed.

## 2026-08-15 - Step 5 closed: 7B engine on Kaggle, 12-page bench

The 7B run finally landed after burning through three distinct Kaggle
environment gotchas, each one page deeper into the stack:

1. **Kernel v2** (after phone verification unblocked internet): died on
   `StopIteration` - `/kaggle/input` looked empty. Not a mount flake:
   **Kaggle moved dataset mounts** to `/kaggle/input/datasets/<owner>/<slug>`;
   our discovery only looked one level deep. Fix: recursive
   `rglob("pages.json")` with a 3-min mount-wait (kernel v3 diagnosed it,
   v4 carried the fix).
2. **Kernel v4**: input found, model downloaded, generation started - then
   `cudaErrorNoKernelImageForDevice` on the first `generate`. Kaggle handed
   us a **P100 (sm_60), which Kaggle's own preinstalled PyTorch no longer
   supports** (needs sm_70+). Fix: pin `"machine_shape": "NvidiaTeslaT4"`
   in kernel-metadata.json (values: NvidiaTeslaT4 / NvidiaTeslaP100 /
   Tpu1VmV38 - found in the kagglesdk source, not documented anywhere).
3. **Kernel v5 (T4 x2)**: clean run, all 24 generations, ~80 min. RUN_DONE
   present, 12/12 pages x 2 prompts.

Windows footnote: `kaggle kernels output` writes the log with the ANSI
codepage and dies on the kernel's unicode progress bars, leaving a 0-byte
file - set `PYTHONUTF8=1` before any kaggle CLI call that downloads logs.

**Box convention (the parked overlay check) caught a real bug.** The 7B via
transformers does NOT emit original-image pixel coords like the 3B via
Ollama - it emits pixel coords in the *processor-resized* image (Qwen native
grounding space; MAX_PIXELS caps pages at ~840x1176). First ingest normalized
against original dims and the overlay showed every box squashed into the
top-left - the exact failure mode the adapter docstring warned about.
`ingest_remote_results.py` now replicates `smart_resize` and normalizes
against the resized dims; re-overlay shows boxes landing on the right table
rows full-width (with ~1 row of drift creeping in toward page bottom - model
imprecision, same class as the 3B's drifting spacing, still row-pointer
grade).

**Results, all 12 stride pages, greedy, prompt v2 (bench-7b-v2):**
recall **0.944** (3B v2@16k 3-page: 0.818; 3B v1 12-page: 0.60),
value-grounded **0.985**, dec-cov **0.996**, unit-leak **0.059** vs 3B v2's
**0.487** - the 4b "format discipline is 7B territory" hypothesis confirmed
head-on. 12/12 parse (3B: 10/12), 10/12 contract-valid (3B v2: 0/3). The two
fails are small: train_01467 omits `ref_high` on 6 one-sided ranges,
train_01671 has one evidence-gate catch (a section header claimed as an
item). Timing: 33-497 s/page on the shared T4 x2.

**7B v1 control (bench-7b-v2 vs bench-7b-v1, same pages):** v1 at 7B still
carries its pathology - grounded 0.834, items-with-value 0.897, unit-leak
0.115, train_01671 emits 35 items with only 16 grounded (the empty-value
line-transcription failure, reduced but alive). Recall is comparable (0.952)
but the junk makes it unusable. Verdict symmetry with 4b: **prompt beats
scale for format discipline; scale beats prompt for grounding + recall;
v2@7B gets both.** The parked v3 experiment is dead - unit leak at 0.059
does not justify a prompt fork.

**Confidence is dead weight at 7B too**: 129x1.0 + 12x0.9 across 141 items,
uncorrelated with the actual errors. Gates stay on box presence + count
mismatch. Handwriting stays open - the stride bench has no heavy-handwriting
page; next probe is the Sugam grid fixture through the same kernel.

Steps: 4b was already closed; this closes **step 5**. Next: step 6 parity
(Gemini engine + three-engine table).

## 2026-08-15 - Step 6: three-engine parity - Gemini benched, printed pages solved

Built the third engine: `vlm/gemini/run_bench.py` - direct REST via
`requests` (no new deps), prompt sent verbatim, JSON mime type only (the
no-grammar-near-boxes rule), shared adapter -> validate -> unchanged scorer,
resumable like the other runners. Key lives outside the repo
(`~/.gemini/api_key`; `GEMINI_API_KEY` env and a gitignored `vlm/.env` also
work, added on owner request).

**Environment gotchas (one dead run each):**
- `gemini-2.5-flash` still appears in ListModels but generateContent 404s:
  "no longer available to new users". Pinned `gemini-3.7-flash` (fixed
  version, not `-latest`, for reproducibility).
- The free tier is now **20 requests/day per model**
  (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, read from the 429
  body - the docs no longer publish numbers; resets midnight Pacific). The
  12-page v2 sweep + probes burned the day; the v1 control got 3/12 pages
  before flatlining on 429s. This guts the PROJECT_OVERVIEW 4b assumption of
  ~1,000-1,500 RPD - dated correction added there: per-model quota means
  spreading across Flash variants multiplies budget, and the open-weight
  engines become the volume path with Gemini as the precision path.
- `thinkingBudget: 0` is accepted but 3.7 keeps a ~60-token thinking floor;
  actual `thoughts_tokens` recorded per page.

**Box convention (overlay-confirmed, train_00002 + dense train_00188):**
Gemini emits the prompt's `[x0,y0,x1,y1]` ORDER at its native **0-1000
scale** - a third convention after 3B (original pixels) and 7B (resized
pixels). The adapter's `suspect_normalized` audit flagged it on page one;
`--box-space norm1000` normalizes correctly. Boxes are the tightest of any
engine: exact row spans, not coarse row pointers.

**Results, v2 over all 12 stride pages (`bench-gemini-v2`):** recall 0.992,
value-grounded 1.00, dec-cov 0.984, unit/flag leaks 0.0, **12/12
contract-valid**, 139 items, 3-13 s/page (44-64 s on retry pages). The
three-engine table on the same pages, same referee:

| metric          | 3B v1 | 7B v2 | Gemini v2 |
|-----------------|-------|-------|-----------|
| pair recall     | 0.60  | 0.944 | 0.992     |
| value grounded  | 1.00  | 0.985 | 1.00      |
| decimal cov     | 0.65  | 0.996 | 0.984     |
| unit leak       | -     | 0.059 | 0.0       |
| contract-valid  | 3/12  | 10/12 | 12/12     |

**v1 control (3/12 pages before the quota wall):** perfect scores,
indistinguishable from v2 - Gemini is prompt-insensitive where both Qwen
engines live or die by the prompt. The interesting control pages
(train_01467, train_01671 - the v1-pathology pages) are in the pending 9;
finish after reset: `uv run python gemini/run_bench.py --prompt v1
--box-space norm1000`.

**Confidence question closed (final engine checked):** Gemini shows real
dynamic range (0.7-0.99) and its lone 0.7 correctly marked the one
redaction-bar-occluded row on train_00188 - first genuine signal anywhere -
but one flag per 139 items gates nothing. Gates stay box + count.

Steps: this closes **step 6**. Open threads: 9 Gemini v1-control pages
(tomorrow, ~2 min), handwritten Sugam fixture through the 7B kernel,
3B v2@16k extension to 12 pages when CPU is cheap.

## 2026-08-15 - Backend started: Neon Postgres schema live, FastAPI scaffold, Docker

Kickoff of the real backend (`backend/` - FastAPI + SQLAlchemy 2.0 async +
Alembic, uv-managed; everything stays in this repo per owner decision).

**Neon setup verified:** two databases (prod = direct endpoint, dev =
pooled/PgBouncer), Postgres 18.4. The passwords embedded in the .env URLs
were stale - the standalone DB_PASSWORD values were correct; root .env
rewritten with working URLs, `DB_PASSWORD-DEV` renamed (hyphen is invalid in
env names), APP_ENV added. Neon Auth confirmed provisioned: managed
`neon_auth` schema (user/session/account/jwks/...). App tables reference
neon_auth."user".id as indexed text with NO cross-schema FK on purpose.

**Schema v1 (contract-aligned), applied to BOTH dev and prod** via alembic
(`20260815_925ebc500784_initial_schema`): reports (dedupe on user_id+sha256)
-> pages (one page = one model request; image_sha256 for cache-by-hash) ->
extractions (append-only engine runs; cache key page+engine+prompt_version;
full contract JSON in JSONB) -> extracted_items (flattened, text-as-printed,
loinc_code slot for the normalization phase) + quota_ledger (per provider
model per Pacific day - load-bearing at Gemini's 20 RPD/model).

**Windows gotcha that cost three debug rounds:** psycopg async cannot run on
the ProactorEventLoop, and since uvicorn 0.36 the CLI builds its loop from
its own factory - a policy set at import time is ignored. Fix:
`app/winloop.py` selector-loop factory + `python -m app` entrypoint that
passes it on win32 (also: a killed `uv run` wrapper leaves the child server
orphaned on the port - the first "still broken" 500 was a stale process).
Linux/Docker unaffected.

**Docker ready and tested end-to-end:** `backend/Dockerfile` (uv image,
lockfile layer caching, secrets only at runtime via env_file) + root
`docker-compose.yml` (no local Postgres - DB is Neon). Verified: image
builds, container /health does a real Neon round-trip
(`{"status":"ok","env":"dev"}`), and the one-off in-container migration
command exits 0.

Next in backend: upload endpoint + ingestion pipeline (PyMuPDF page split,
pdfplumber for digital pages), then VLMClient with quota-aware routing.
Still pending in vlm: 9 Gemini v1-control pages after quota reset,
handwriting probe.

## 2026-08-15 - Backend: upload + ingestion slice working end-to-end

`POST /reports` -> hash dedupe -> background ingestion -> `GET /reports[/id]`.
Compose moved into backend/ (owner call: per-component stacks, one dying
must not stop the rest; vlm needs no docker).

Ingestion per PROJECT_OVERVIEW 4a: PyMuPDF text-layer probe (>=50 chars =
digital), digital pages store pdfplumber text in the new pages.text column
(migration 45b4b3665135, applied dev+prod) and never cost a model call;
scanned pages render to PNG at 200 DPI (A4 -> 1654x2339, exactly the page
class the vlm bench validated) with image_sha256 as the future extraction
cache key. Uploads are content-addressed (data/uploads/<sha256>), data/
gitignored. Blocking work runs via asyncio.to_thread; the background task
owns its own session; failures mark report.status=failed instead of
crashing the app.

Tested live against Neon dev: scanned jpg -> page row (scanned/pending,
1648x2328); generated digital pdf -> digital/extracted, text stored;
re-upload -> 200 + same report id (zero rework); text/plain -> 415.

Gotchas: naming a column `text` shadows sqlalchemy.text() inside the class
body ('MappedColumn' object is not callable at import) - the import is now
aliased to `sql`; PyMuPDF deprecated `import fitz` -> `import pymupdf`.

Next: VLMClient slice - extraction engines behind one interface, quota
ledger enforcement, wire scanned pages from 'pending' to real items.

## 2026-08-20 - Backend: VLMClient slice - Gemini engine, quota ledger, cache-by-hash

Extraction engines now sit behind one interface (`app/vlm/engines.Engine`);
`GeminiEngine` ports the step-6 bench runner exactly (v2 prompt verbatim,
gemini-3.7-flash, norm1000 boxes, thought-part-safe parsing). The contract
(schema + validate + normalize_boxes) is VENDORED into app/vlm/ because the
docker build context is backend/ only - parity with vlm/contract/ proven by
running all 10 fixtures through both copies (0 mismatches).

`app/extract.py` runs each pending scanned page through the cost ladder:
already-valid extraction -> skip; cache-by-hash (same image_sha256, any
report/user) -> copy payload as a new append-only row with cached_from
lineage (migration 6cfe744d2f28), zero requests; else atomically spend a
quota_ledger slot (Postgres upsert guarded by requests_used < limit, Pacific
day) and call the engine. Quota exhausted leaves pages PENDING for the next
run, never failed. Raw model text saved as on-disk evidence per page.
New endpoints: POST /reports/{id}/extract (202), GET /reports/{id}/items
(newest valid extraction per page, DISTINCT ON).

E2E tested with GEMINI_DAILY_LIMIT=1 so ONE real request covered all paths:
live extraction (train_00002 -> 2 items, matches bench), cache hit for a
second user uploading the same bytes (cached=true, items identical, ledger
still 1), quota block (second image stayed pending). Test rows cleaned up.

Gotcha of the day: the dev Neon password in the root .env no longer works -
it now holds prod's password for both DBs (probably overwritten during a
console round-trip). Prod verified fine and migrated to head; dev migration
is BLOCKED until the dev password is restored from the Neon console. E2E ran
against prod under e2e-test users, rows deleted after. Docker Hub pulls also
flaked (CDN EOF on the same blob) so no local test Postgres this time.

Next: fix dev .env password + migrate dev to head; auto-extract option after
ingestion; Neon Auth JWT slice; digital-page text -> items parsing.

Addendum (same day): dev password restored in .env by owner - dev connects,
migrated to head 6cfe744d2f28 (cached_from verified), /health ok on dev.
Both environments back at head; the slice is fully live on dev and prod.

## 2026-08-20 - Backend: stub engine, auto-extract, gitignored E2E suite

StubEngine joins GeminiEngine behind the Engine interface (EXTRACT_ENGINE
setting, gemini default): canned contract-valid doc, zero network, zero
quota - proves the interface with a second implementation and lets tests
exercise the FULL pipeline (ledger, validation, persistence, cache) free.
AUTO_EXTRACT=true chains extraction straight after ingestion (default off -
manual trigger protects the 20/day quota during testing). PORT env for the
dev entrypoint so test servers run on side ports.

E2E suite at backend/tests/e2e_api.py - LOCAL ONLY, gitignored (owner call:
test scripts stay uncommitted). Five phases, each spawning its own server
process with its own env against dev Neon: (A) upload/ingestion edges - 415/
413/422, corrupt pdf and image -> failed with error, mixed digital+scanned
pdf, dedupe, cross-user isolation; (B) extraction - 409/404s, stub success,
idempotent re-queue, cross-user cache hit; (C) quota at limit=1 - cache
spends nothing, over-limit stays pending, re-queue eligible; (D) auto-
extract; (E, --live flag) one real Gemini request. Unique STUB_MODEL nonce
per run = fresh ledger row = repeatable same-day. Full DB cleanup at exit.

Result: 34/34 passed (incl. live Gemini: same CRP + Ionic Calcium items as
the step-6 bench). Dev DB left clean.

## 2026-08-20 - Decision: voice slice scheduled after backend, before frontend

Voice logging (the plan's differentiator #3) is now explicitly ordered:
finish the backend (Neon Auth JWT, digital text->items, extracting-recovery
sweep), then build the voice slice, THEN start frontend - so the frontend
builds against the full API surface in one pass. Shape: `asr/` as its own
component (own docker stack) behind an ASREngine interface - WhisperEngine
(faster-whisper, local, dev+demo) first, BhashiniEngine for hosted deploys
(whisper `medium` ~2-3 GB RAM doesn't fit Render/Railway free tiers), stub
for tests - same engine-swap pattern extraction already proved. Parse +
confirm stays in the backend (POST /vitals/voice -> candidate, confirm
commits; needs a vitals table). Owner is registering for the Bhashini API
key in the meantime. Logged in PROJECT_OVERVIEW.md Decisions Log.

Addendum (same day) - Bhashini pricing verified: two entities share the
name. bhashini.gov.in = the government program (MeitY/ULCA) - free for PoC
only per its API docs; "production systems or integrators charging
end-users" need the paid version. bhashini.ai = an unrelated PRIVATE company
selling subscriptions (Rs 250/month individual) - the price tag the owner
saw; never register there. Capstone dev + thesis demo fit the free PoC tier;
Whisper local remains the zero-cost anchor beyond that. Register via the
ULCA portal on bhashini.gov.in.

Addendum (same day) - decision revised: ASR goes Bhashini-ONLY. Backend
wraps up first; Bhashini is set up only if genuinely free for our use
(verified: gov ULCA free PoC tier covers all capstone scope). Whisper/
faster-whisper is NOT built - no local weights, no asr/ container; ASR
becomes a thin API client in the backend. ASREngine interface stays so
Whisper can slot in later only if Bhashini proves not-free or unreliable.

## 2026-08-21 - Backend wrap-up 1/3: Neon Auth JWT verification live

Backend wrap-up started (owner: slow and steady, verify everything before
frontend). First slice: real identity. X-User-Id is gone from the API -
every /reports* endpoint now takes `Authorization: Bearer <jwt>` through
one dependency (`app/auth.py`, `current_user_id`).

**Facts established empirically before writing code** (dev branch,
sign-up -> /token -> decode): Neon Auth here is the Better-Auth-based
flavour with ONE auth server PER BRANCH at
`https://<endpoint>.neonauth.<region>/<db>/auth` (prod = ep-rough-
wildflower, dev = ep-dark-rice, different signing keys; both serve
`/.well-known/jwks.json`). Tokens: EdDSA/Ed25519, 15-min `exp`, `iss` AND
`aud` = the auth host ORIGIN (no path), `sub` = `neon_auth."user".id`
uuid, `kid` matches the JWKS. Email+password sign-up is enabled with no
email verification and localhost allowed; the session comes back as the
`__Secure-neon-auth.session_token` cookie (bearer session tokens are NOT
accepted by /token). A user created on the dev auth server lands in the dev
branch's `neon_auth."user"` - dev/prod identity is fully separated.

**Implementation:** PyJWT (`pyjwt[crypto]`) + PyJWKClient (set cached 1 h,
auto-refetch on unknown kid -> rotation needs no restart; the blocking
fetch runs in a worker thread). Checks: signature, alg pinned to EdDSA,
iss/aud = issuer origin, exp/iat/sub required, 30 s leeway; `banned` claim
-> 403; bad/missing token -> 401 + `WWW-Authenticate: Bearer`; JWKS
unreachable -> 503 (not 401 - the token may be fine). Config: auth URL is
DERIVED from the selected DB URL (same endpoint id + region, `-pooler`
stripped) with `NEON_AUTH_URL` / `NEON_AUTH_URL_DEV` overrides;
`AUTH_MODE=header` keeps X-User-Id for local curl/Swagger poking and the
app REFUSES to start with it under APP_ENV=prod (lifespan guard). /health
now reports the auth mode.

**Verification (gitignored suite, 52/52):** new Phase 0 signs REAL users
up on the dev auth server (`tests/neon_auth.py`, emails
`e2e-<label>-<nonce>@sehatsathi.test`, deleted at teardown - cascades to
session/account) and every later phase runs under real JWTs (refreshed
before the 15-min expiry). Negative cases: no header, X-User-Id alone,
Basic scheme, garbage, tampered signature, payload swapped to another
user's id, forged token with valid claims + the REAL kid signed by our own
Ed25519 key, unknown kid (exercises the JWKS refresh path), alg=none -
all 401. Positive: real token 200, upload owned by `sub`, spoofed
X-User-Id next to a valid token ignored (404 on the other user's report),
token from a separate sign-in session works, header mode works in dev,
prod+header refuses to start (rc != 0, message checked).

**Test-harness gotcha (Windows):** the venv `python.exe` is a launcher
that runs the real interpreter as a child, so `Popen.terminate()` orphaned
a server from an earlier crashed run; it kept port 8123 (Windows lets a
second listener bind) and answered the next run's requests with the wrong
env -> 9 phantom failures that looked like auth bugs. Fixed in the harness:
port-busy pre-check, `taskkill /T` tree kill, wait-until-port-free after
stop. Also psycopg needs `%%` for a literal `%` inside a parameterized
`like`. Dev DB left clean (e2e pages 0, extractions 0).

Remaining wrap-up: digital-page text -> items (zero model cost), then the
extracting-status recovery sweep.

## 2026-08-21 - Backend wrap-up 2/3: digital pages -> items (pdftext, zero model cost)

- New `backend/app/digital.py`: the "pdftext" engine. pdfplumber text lines
  (with char positions) -> contract items. Precision-first v1 grammar:
  scan each line for row tails `<value> [flag] [unit] [ref range]` with
  finditer (multi-column lines give one row per tail); a tail is a result
  only with a whitelisted unit OR a reference range; ref-only rows must have
  the value inside [low/10, high*10] (phone/id guard); a META_NAME list
  (age, page, reg no, patient id, tel, ...) never becomes an item. Values are
  strings exactly as printed, flags go to raw_text, header lab_name /
  report_date taken as printed. Qualitative results and wrapped names are a
  recorded v1 limit (page warning), never a guess. PARSER_VERSION sits in
  the prompt_version slot; MODEL_ID = pdfplumber-<version>.
- Boxes are real: built from char spans, normalised through the vendored
  normalize_boxes. Verified against the PyMuPDF render: parsed box vs ink
  bbox within 2/1000 on a portrait page AND on a landscape page drawn with
  rotate=90 + /Rotate 90 (pdfplumber reports chars in displayed space, same
  as the renderer). Lesson: a page with horizontal text plus /Rotate 90
  displays vertical text - that is not the rotated-report case.
- Ingestion now renders EVERY page to PNG (uniform viewer: image + boxes for
  any page kind) and parses digital pages in the same pass; the page status
  comes from the contract verdict, not hardcoded "extracted". Evidence file
  `<index>.pdftext.raw.txt` like the VLM engines.
- extract_report(): digital pages lacking a valid pdftext row at the current
  PARSER_VERSION are re-parsed from the stored upload first (crash recovery
  and parser-upgrade path, still zero cost), then the scanned ladder runs.
  `digital_pages_needing_parse` / `scanned_pages_eligible` statement
  builders are shared by the API count and the worker so `queued_pages`
  can never disagree with what the worker does.
- Verification: tests/parser_cases.py (gitignored) 72/72 - 60 text cases
  drawn from the 553 distinct raw_text lines in the bench ground truth plus
  metadata traps, pdfplumber round trip, cover page, rotation/ink alignment.
  E2E suite phase F (26 checks) 78/78 in 523 s: ingest-time items without
  /extract, exact rows, box order, two-column split, evidence gate, header
  payload, cover-page warning, queued_pages semantics, idempotence, deleted
  row -> re-parse, v0 row -> v1 appended (lineage kept, newest served),
  user isolation. Dev DB clean after teardown.
- Frontend implication: /items is engine-agnostic; `engine` = "pdftext"
  lets the UI show a "text layer" badge, and digital pages now have a PNG +
  width/height for the same overlay component as scanned pages.
- Next: wrap-up 3/3 extracting-status recovery sweep; then Bhashini voice.

## 2026-08-21 - Backend wrap-up 3/3: recovery sweep for stranded work

- New `backend/app/recovery.py`. Two states are written before slow work
  and cleared after it, so a crash in between stranded them forever:
  pages 'extracting' (set with the quota slot before the model call) and
  reports 'processing' (set before ingestion). Sweep: pages extracting
  longer than STALE_AFTER_S (900 s) -> pending (the spent slot stays spent -
  honest ledger; the next /extract re-runs, append-only lineage); reports
  processing OR still uploaded that long -> drop partial pages, reset, and
  re-run ingestion from the content-addressed upload on disk.
- Runs at startup, every RECOVERY_INTERVAL_S (60 s) as a lifespan task, and
  scoped to one report on POST /extract; that endpoint answers 409
  "ingestion had stalled and was re-queued" when it re-queues. Re-ingestion
  is scheduled with asyncio tasks, not FastAPI BackgroundTasks (those are
  dropped when the request ends in an HTTPException).
- Safety: STALE_AFTER_S must exceed the engine call timeout (Gemini 300 s)
  so a live call is never flipped; prod refuses to start otherwise.
- Verification: E2E phase G (15 checks) - stale extracting released by
  /extract and re-run (ledger +1 exactly), fresh extracting left alone,
  startup sweep releases with no API call, stale processing -> 409
  re-queued -> re-ingested with pdftext items, fresh processing -> plain
  409 untouched, startup sweep re-ingests, stale 'uploaded' recovered,
  periodic sweep with short thresholds releases within seconds. Full suite
  93/93 in 669 s; dev DB clean.
- Run 2 had one transient failure ("corrupt image -> report failed") on a
  crawling Neon dev branch (2-5 s per call); reproduced the path in
  isolation (uploaded -> processing -> failed in 8 s, correct). Root-cause
  candidate: ingest_report's first commit is outside its try/except, so a
  DB hiccup there kills the task and leaves the report 'uploaded' - added
  that state to the sweep. Harness now keeps each server's stdout/stderr
  under backend/tests/logs/ (gitignored) so the next oddity has a trace.
- Backend wrap-up complete (JWT, pdftext, recovery). Next: Bhashini voice
  slice (gov ULCA registration first), then frontend.

## 2026-08-22 - Frontend slice 1: Next.js PWA, Neon Auth, upload -> report viewer with evidence boxes

Owner call: start the frontend now while the Bhashini (ULCA) registration
is pending; voice stays a placeholder tile. Design from PLAN.md section 1
(the Dribbble reference itself is unreachable - CDN blocks every fetch
route - so the written spec was the source: sage + cream palette, rounded
cards, pill rows, four big home actions, raised contrast, 48 px targets).

- Backend additions a browser cannot live without: CORS allow-list
  (`CORS_ORIGINS`, bearer-only so no credentials mode) and
  `GET /reports/{id}/pages/{index}/image` (rendered PNG, ownership through
  the report, private cache). E2E phase H (10 checks): preflight allowed
  from localhost:3000 / refused for a foreign origin, PNG size matches the
  advertised width x height for a digital and a scanned page, 401/404s.
- `frontend/`: Next.js 16.3 (App Router, Turbopack), Tailwind 4 tokens,
  TanStack Query 5, lucide icons, PWA manifest + generated icons. Auth via
  `@neondatabase/auth/next` 0.5 beta: first-party HttpOnly+Secure cookie
  session through `/api/auth/[...path]`, `proxy.ts` guards `/` and
  `/reports/*`, sign-in/up as server actions. API calls carry the 15-min
  EdDSA JWT. PLAN's "Auth: Clerk" line superseded (Neon Auth, decided with
  the backend JWT slice). Feature-driven layout (lib/api, features/*,
  components/ui); every string in `lib/strings.ts` for the Hindi pass.
- Screens: home (greeting, 4 action tiles, recent reports), upload
  (type/size checks, duplicate -> existing report), reports list, report
  detail: 2 s polling while busy, page tabs, page PNG with 0-1000 evidence
  boxes hover-linked to the item rows, value-as-printed + printed range +
  above/below-range by arithmetic only, confidence hints, source line
  (text layer vs AI engine, cached), "Read with AI" for scanned pages,
  409 re-queued surfaced as a restart, disclaimer on every items list.
- Verification (frontend/tests/, gitignored like backend/tests/):
  `run.py` part 1 = HTTP auth chain through the Next handler (12 checks:
  Secure cookies, /api/auth/token JWT with the dev branch iss/aud, backend
  accepts it / rejects a tampered one, proxy redirects, sign-out revokes
  the token). Part 2 = Playwright (Chromium under D:\apps\playwright) on
  Pixel 7 + 1280x800 desktop: sign-up -> upload the 3-page fixture ->
  5 text-layer items with 5 boxes, bilirubin flagged above range -> AI
  read of the scanned page (stub engine; second viewport hit cache-by-hash
  and the UI showed "from an identical page read earlier") -> duplicate
  upload lands on the same report -> sign-out locks pages -> sign-in ->
  wrong password refused. Green on both; dev DB cleaned.
- Three real bugs the browser run caught, all fixed: (1) Neon Auth
  answers "Invalid origin" for http://127.0.0.1:3000 - only the
  `localhost` origin is allowed in dev, so that is the dev URL;
  (2) polling race - POST /extract answers 202 before its background task
  flips pages to `extracting`, the refetch saw `pending`, nothing looked
  busy, polling stopped and the finished read never appeared -> bounded
  2-minute grace window after queueing; (3) `authClient.token()` is routed
  through the adapter's get-session cache (`/token` and `/get-session`
  map to the same hook), so after `useSession()` warmed it the call
  returned the session object with no token = "session ended" on every
  fresh page load -> the client fetches `/api/auth/token` directly with
  the cookie. Also noted: the proxy trusts its signed session_data cache
  cookie for up to 5 min after sign-out (sessionDataTtl); data access is
  dead immediately because no JWT is issued.
- Harness gotcha: httpx's cookie jar refuses Secure cookies over plain
  http (browsers treat loopback as secure) - the HTTP part sends the
  Cookie header itself.
- Next: voice slice once the ULCA key exists (tile already reserved);
  trends/doctor tiles need the LOINC + summary slices; Serwist offline
  shell; Hindi strings table; report delete endpoint + UI.

## 2026-08-23 - Frontend wrap-up: logo + icons, explicit dark mode, tokens, Lenis + anime.js

Owner asks: a proper icon everywhere + favicon, nicer colour profile,
dark mode the user switches explicitly (must NOT follow the OS; light must
not look dull), anime.js + Lenis set up properly, Playwright usable for
frontend checks (device-local only).

- Logo: one SVG mark (leaf with a pulse-line midrib) in
  `src/components/logo.tsx` and `src/app/icon.svg` (favicon). PNG set
  rendered from it with the Playwright Chromium (`scripts/render-icons.mjs`:
  192/512, maskable with safe-zone padding, apple-touch 180, 64/32);
  favicon.ico built from the 64 px PNG with Pillow. Wordmark in the header;
  SVG marked decorative next to text (the header link read "Sehat Sathi
  Sehat Sathi" to screen readers before).
- Colour: semantic tokens in globals.css (bg/surface/surface-2/border/fg/
  muted/accent/-strong/-soft/-fg/warn/bad/info + -soft) for :root (bright
  cream + sage, AA everywhere) and .dark (green-charcoal, lifted sage);
  Tailwind 4 `@theme inline` maps them to utilities, `@custom-variant dark`
  keys on the .dark class. Every component migrated off the raw palette.
- Dark mode: next-themes, attribute=class, defaultTheme=light,
  enableSystem=false (OS preference ignored on purpose), storageKey
  sehat-theme; toggle in the header + auth screens, spins its icon, keeps
  the browser theme-color in sync. Fixed a real hydration mismatch the new
  console-error assertion caught (toggle's aria-label derived from the
  stored theme before mount -> now light until mounted).
- Motion: Lenis root smooth scroll (touch native); anime.js v4 useReveal()
  stagger on tiles, report cards, item rows; reduced-motion respected.
- Sign-out is now a hard navigation (drops query/object-URL/SDK caches).
- Backend: DB_PREFER_IPV4 (default on) - `do_connect` hook pins each new
  connection to the A record. Found because today this machine's IPv6
  path to Neon stalls: 47 s per connect (async and sync alike), 1.9 s with
  hostaddr IPv4; /health was timing out at 180 s. Per-connect DNS so an IP
  change can't strand the pool; lookup failure falls back to libpq.
- Verification: Playwright (Pixel 7 + desktop) green with the new checks:
  OS dark emulated -> app stays light; toggle -> .dark, localStorage,
  survives reload and full navigations; light restored; favicon link is
  icon.svg; zero console errors/warnings. Suite budgets raised (expect
  60 s, test 420 s) because every step is a Neon round-trip on a slow day
  - the two "failures" on the way were 15 s waits on 18 s renders, not
  bugs. `next build` clean; backend suite re-run after the db.py change.
- Harness: Bash heredocs here turn `
` inside quoted strings into real
  newlines (twice now) - write such lines with chr(10)/Edit instead.
- Playwright stays device-local: browsers in D:pps\playwright, specs in
  gitignored frontend/tests/; only the inert devDependency + config are in
  git.

## 2026-08-27 - Docker image refreshed; env file moved to backend/.env

**Env consistency:** the repo-root `.env` moved to `backend/.env` - every
component now owns its env file (frontend/.env.local, vlm/.env, backend/.env).
`app/config.py` reads only `backend/.env` (the two-file root+override chain is
gone), compose's `env_file` is now `.env`, and all docstrings/READMEs updated.
`GEMINI_API_KEY` added to backend/.env locally: the `~/.gemini/api_key`
fallback does not exist inside a container, so Docker needs it in the env
file (documented in backend/README.md).

**Docker rebuilt + properly tested:** image was 5 commits stale (Neon Auth
JWT, pdftext ingest, recovery sweep, CORS/page-image/DB_PREFER_IPV4 all
missing). Rebuilt and verified with a new container smoke suite
(`backend/tests/docker_smoke.py`, gitignored like the rest of tests/):
starts the container itself via `docker compose run --service-ports` with
the stub engine (zero Gemini spend), then over the published port: health
(cold Neon connect from the Linux container - the IPv4 hook works there
too), CORS preflight allow/refuse, 401 gate, real Neon Auth JWT, upload ->
ingest -> stub extract -> items (Haemoglobin) -> page PNG with private
cache, cross-user 404, `alembic current` as a one-off exec, and the default
container env resolving dev + gemini engine + key present. 15/15; dev-DB
rows and auth users cleaned up after.

## 2026-09-01 - Gemini key out of the URL; report page action panel; theme reveal

**Security fix (found from the user's container log):** a Gemini 503 traceback
printed the request URL, and the URL carried `?key=<api key>`. Both callers
now send the key in the `x-goog-api-key` header (`backend/app/vlm/engines.py`,
`vlm/gemini/run_bench.py`) - httpx/requests put the URL in every
HTTPStatusError/HTTPError message, so the query string was a log leak by
construction. The exposed key is being rotated by the owner (it also sat in
this chat's transcript). Verified header auth with a quota-free `models.get`.
The 503s themselves were Gemini "overloaded" - three retries with backoff
(~2 min), then the page went `failed`, which the UI shows as "Couldn't read"
+ Try again. The running container needs `docker compose up --build` to pick
up the fix.

**Report page redesign (user: "ui looks very bad"):** the old page had two
identical CTAs (banner + side card, both POST /extract), a page image sized
to 3/5 of the width (~1500 px tall), and a right column that was empty or a
lone spinner. Now: ONE action panel (`features/reports/read-panel.tsx`) that
has real content in every page state - pending (what the read gives you +
the button; "Read N pages with AI" when several are unread, since the API
reads them together), reading (spinner + skeleton rows), failed (why + Try
again), read (values list in a card, rows on surface-2). Layout is
`1fr | 20-24rem` on desktop with the panel sticky and self-scrolling; the
image is capped to the viewport height ("Fit to screen" / "Larger" toggle,
CSS `min(100%, (100dvh - 9rem) * aspect)`); on phones the panel sits ABOVE
the image until the page is read. "Needs reading: N pages" moved into the
header as a warn badge (the local Playwright spec's text/role locators all
still resolve: tabs, "Scanned", "Needs reading: 1 page", "Read this page
with AI", "Read", item-row/item-box/page-viewer test ids).

**Password show/hide:** `features/auth/password-field.tsx` - eye button
inside the field, accessible name via sr-only text (NOT aria-label, so
`getByLabel("Password")` keeps resolving to the input alone), 44 px target.

**Theme switch animation (user request):** circular reveal from the click
point using the View Transitions API - `startViewTransition` + a clip-path
circle animated on `::view-transition-new(root)`; default cross-fade disabled
in globals.css; a `theme-switching` class kills CSS transitions while the
snapshots are taken (otherwise the new snapshot is captured mid-fade). The
class is applied synchronously inside the transition callback (next-themes
applies it in an effect - too late for the snapshot). Reduced-motion and
browsers without the API get the plain swap.

**Verification:** tsc + eslint clean; a local Playwright script
(`frontend/tests/shot_redesign.mjs`, gitignored) signed up a throwaway user,
uploaded a Kaggle scan (no AI read - zero quota), and screenshotted sign-in
with the toggle, the report page light/dark/"Larger" and mobile - no console
errors; test user + report deleted from the dev DB afterwards.

## 2026-09-01 - Docker data volume; re-upload restores lost files

**Bug (from the user's log after the rebuild):** `FileNotFoundError:
/app/data/pages/<report>/0.png`. The container kept uploads and page PNGs in
its own writable layer (DATA_DIR=/app/data, no volume), so recreating the
container for the key fix wiped every file while the rows in Neon survived -
"Read with AI" then failed on the file read, not on Gemini.

**Fixes:** (1) `docker-compose.yml` mounts the named volume `backend-data`
at `/app/data` - survives `up --build` and recreates, only `down -v` drops
it. (2) `POST /reports` on a duplicate hash now checks the files are actually
on disk; if not it clears the pages (delete-orphan cascade takes extractions
and items with them - they pointed at files that no longer exist), stores the
upload again and re-runs ingestion under the SAME report id, answering 200
`uploaded`. So a user whose files vanished just uploads the same file again.
(3) `extract.py` logs a missing page image as one clear error line with the
recovery hint instead of a generic engine traceback. README documents both.

**Verification:** local API suite 103/103; `docker_smoke.py` extended and
green 22/22 - the new checks stop the container, start a second one and
fetch the page image (volume works), then rm the page dir inside the volume,
re-upload the same bytes (200, same id, status uploaded), wait for
re-ingest and fetch the image again. Container rebuilt and running with the
volume. Also confirmed during this session that Gemini's Flash tier itself
was returning 503 "high demand" (3.7 and 3.5) even for a 5-token text
prompt; only 3.1-flash-lite answered - not switched (unbenchmarked).

## 2026-09-07 - Prediction & precaution layer planned; synopsis docx updated

**Decision (owner):** the project adds a prediction layer on top of
tracking/recording - graded, non-diagnostic precautions for a small set of
conditions only: blood sugar (type 2 diabetes risk), blood pressure, common
heart-disease risk. Plan recorded as PLAN.md section 7; the section 1 "no
disease-risk framing" rule is narrowed (separated, banded precaution layer
allowed; still no health scores, still no diagnosis).

**Design:** two tiers behind one PredictionEngine interface, contract-first
like extraction. Tier 1 (core): published risk scores as pure unit-tested
functions - FINDRISC, WHO CVD risk charts 2019 - plus BP banding and a
least-squares trend flag toward the printed-range boundary; verified against
each score's published worked examples. Tier 2 (extended): scikit-learn
logistic regression on public datasets (Pima diabetes, UCI heart) with
AUROC + calibration reported. Inputs: user-confirmed values + optional
profile + logged vitals; never unverified extractions. Storage: append-only
risk_assessments rows (inputs snapshot, model id+version, score, band).
UI: three bands only (no action / worth watching / discuss with your
doctor), values that drove it, disclaimer. Builds after verify-and-correct
and LOINC/trends. Migraine/thyroid/anaemia = future scope.

**Synopsis docx** (D:\NOTES\MCA 3\capstone\...) updated in place via
python-docx (backup kept in session scratchpad): new section 5.5 Prediction
and Precaution Layer (old 5.5/5.6 renumbered 5.6/5.7); threaded through
abstract, keywords, 1.1, 2.2, problem statement, objectives, 5.2 outputs,
5.3 principles, deliverable scope, novelty (now five contributions), tech
stack table, week plan, 6.4 testing, outcomes, limitations, future scope,
conclusions. References added alphabetically with hyperlinks: Lindström &
Tuomilehto 2003 (FINDRISC), WHO CVD Risk Chart Working Group 2019,
Pedregosa et al. 2011 (scikit-learn). Index page numbers left as-is - Word
repaginates; owner should refresh them before submission.

## 2026-09-09 - Prediction layer tier 1 + local-Whisper voice slice built

Owner pulled both forward for the showcase; Bhashini ULCA still stalled, so
the 2026-08-20 escape hatch fired: local faster-whisper (small, int8, CPU)
is the demo ASR behind the ASREngine Protocol (Bhashini re-slots later).

Backend: app/predictions/ (findrisc.py, who_cvd.py, bp.py, trend.py,
values.py, engine.py with PredictionEngine Protocol + DeterministicEngine),
app/asr/ (engine.py whisper/stub, parse.py regex-first vitals parser -
en/hinglish/Devanagari, Devanagari digits, "130 over 85" BP). New tables
health_profiles / vitals_logs / risk_assessments (append-only audit rows,
migration 20260909_126c56a9e6da, applied to Neon dev). Endpoints:
GET /predictions, GET+POST /profile, GET+POST /vitals, POST /vitals/voice
(transcribe -> candidates only; confirm commits, mirroring the extraction
verify-before-commit stance). Bands only ever leave the API - the raw
probability stays in the audit row (never serialized). Frontend: /trends
(3 precaution cards + logged vitals), /profile form, /speak recorder;
precautions section on the report page after extraction; Speak + Trends
tiles un-soon'ed; proxy matcher extended.

WHO CVD 2019 (Kaptoge et al.) ported from the MIT-licensed
WHORiskCalculator 1.0.0 CRAN package - coefficients + south_asia incidence
verified digit-for-digit against the R source AND cross-computed
independently (scratchpad verify_who_port.py: all green, e.g. lab model
55M/140/5.5mmol/smoker -> 0.097787 both sides). FINDRISC checked against
the published scoring sheet (worked example 14/moderate); BP banding
against ACC/AHA 2017 cut-offs.

Tests (local, gitignored): tests/prediction_cases.py - 100+ pure-function
cases incl. parser edge cases (nearest-keyword binding fixed a real bug:
"sugar 140 aur wajan 72" first read 72 as glucose; keyword-after-number
penalty fixed "sugar 140, weight 70"); tests/prediction_api.py - 35 live
API checks (band escalation, append-only reuse-vs-append, user isolation,
voice candidates, 415/422 paths); tests/whisper_smoke.py - real
transcription of a Windows-TTS wav ("sugar 140 ... 130 over 85" recognized
perfectly, 65s cold incl. model load). HF Hub download was blocked (Python
TLS reset; curl fine - same broken-IPv6 network as db_prefer_ipv4), so the
model is fetched out-of-band into data/models/whisper/faster-whisper-small
and the engine prefers that dir. Known deviation, disclosed in the UI:
predictions consume extracted (unverified) values until the
verify-and-correct loop lands; values.py is the single swap-in point.

## 2026-09-09 - Dependabot alerts fixed; Docker image rebuilt (not started)

npm audit matched GitHub's alerts: next 16.3.2 had an UNAUTHENTICATED RCE
on Windows-hosted servers (GHSA-p293-qw3h-jr36, critical - exactly our dev
setup) plus an AVIF image-optimization RCE; fast-uri, js-yaml and sharp
carried high transitive advisories. Fixed: next -> 16.3.4 targeted
install + npm audit fix; audit now 0 vulnerabilities, production build
green. Backend python deps (new: av, ctranslate2, onnxruntime, protobuf,
tokenizers, numpy, huggingface-hub etc.) cross-checked clean against BOTH
pip-audit (PyPA DB) and the GitHub advisory DB via GraphQL - every listed
vulnerable range is below our pinned versions.

Docker: backend image rebuilt with faster-whisper (1.94 GB), container
deliberately NOT started (owner's instruction). Whisper model seeded into
the backend_backend-data volume via a throwaway alpine container
(docker cp into a stopped container would land under the mount point) -
HF cache layout at /app/data/models/whisper, so the container's first
voice request loads from the volume instead of downloading 460 MB.
Gemini key rotation still pending on owner.

## 2026-09-14 - Bhashini ASR live (Whisper becomes the fallback); project status audit

Owner received the Bhashini Udyat (ULCA) credentials: UDYAT_KEY (ULCA API
key) and INFERENCE (Dhruva inference key), added to backend/.env. Probed
live before building: the INFERENCE key authorises the compute call
(dhruva-api.bhashini.gov.in/services/inference/pipeline, Authorization
header) and is rejected there as UDYAT_KEY (401); the UDYAT key works as
the `ulcaApiKey` header on the config call (getModelsPipeline, MeitY
pipeline) with NO userID header - adding one returns 400. Config returned
13 ASR languages; hi -> ai4bharat/conformer-hi-gpu--t4, en ->
ai4bharat/whisper-medium-en--gpu--t4.

Round trips: the Windows-TTS English clip came back verbatim through the en
model. Hindi test audio was generated with Bhashini's own TTS
(indic-tts-coqui-indo_aryan): "...शुगर एक सौ चालीस थी और बीपी एक सौ तीस बटा
पचासी" -> with the `itn` post-processor "शुगर 140 थी और बी पी 130 बटा 85"
(without itn the numbers stay as words - so itn is mandatory for the
parser). The hi model writes English loanwords in Devanagari ("ब्लड प्रेशर",
"ओवर") and occasionally doubles vowel signs ("प्रेेशर").

Built: app/asr/audio.py (PyAV -> 16 kHz mono s16 WAV; av now a direct dep),
BhashiniEngine (service ids cached 24 h, 5 min retry, built-in defaults if
the config call fails), FallbackASREngine (Bhashini -> local Whisper only on
ASRUnavailable: missing/rejected key, network, 5xx - never on undecodable
audio), ASR_ENGINE=bhashini default, ASR_LANGUAGE=hi default,
POST /vitals/voice takes a `language` form field (hi|en, 422 otherwise) and
returns 503 if the service is down with no fallback left; `engine` in the
response is the engine that actually transcribed. Parser: Hindi-model
keywords + BP separators (ओवर/बाय/बटे), NFC + nukta stripping + doubled-matra
collapse. Frontend /speak: Hindi/English picker (default Hindi, kept in
localStorage via useSyncExternalStore), language sent with the clip.

Tests (local, gitignored): tests/bhashini_smoke.py 20/20 live (en wav, two
Hindi clips, browser-like webm/opus, default language, bad/missing key and
unreachable host -> ASRUnavailable with no key in the message, fallback
only for unavailability, junk upload not misclassified);
prediction_cases.py all green incl. 10 new Hindi-output cases;
prediction_api.py voice checks green incl. language hi/en/invalid; frontend
tsc + eslint + production build green.

Status audit the same day: core scope ~50% (foundation, extraction,
evidence viewer, auth, tier-1 precautions done; verify-and-correct, LOINC +
trend charts, glossary/explanations, Hindi UI, doctor PDF, anonymisation,
deploy and evaluation not started).

## 2026-09-14 - Verify-and-correct + localization (English / हिंदी / ਪੰਜਾਬੀ)

Owner call: both pulled forward now, localization via i18n, languages en/hi/pa,
language chosen right after login. Pushed the Bhashini work first
(46a39c6, 9bf22e9, f453443).

Verify-and-correct (contribution #2): append-only item_reviews (confirmed /
corrected with a full field snapshot / rejected / reset; newest row per item
wins, extracted_items never edited; created_at = clock_timestamp so two
decisions in one transaction cannot tie) + user_preferences, migration
87f0866db7f3 applied to Neon dev. Endpoints: items now carry id + review
(status + effective fields); POST /reports/{id}/items/{item_id}/review
(unchanged correction stored as confirmed, 409 for a superseded extraction);
POST /reports/{id}/pages/{n}/confirm (only unreviewed); GET/POST
/preferences. predictions/values.py now reads ONLY confirmed/corrected
values - the 2026-09-09 ordering deviation is closed. UI: Looks right / Fix
/ Remove / Undo per value, the page image cropped to the value's evidence box
next to the fix form, progress bar + "confirm the remaining N", boxes coloured
by verdict.

Localization: typed dictionaries (en.ts reference; hi.ts/pa.ts must match,
missing key = type error), cookie locale resolved on the server (html lang,
titles), no /[lang] segment (auth proxy + Neon Auth redirects untouched).
First-login language screen (each option in its own script), header switcher,
account preference. Voice: Speak defaults to the UI language, Punjabi added
(Bhashini indo_aryan conformer; parser gains Gurmukhi keywords/digits,
nukta/addak normalisation, nearest-keyword rule that no longer lets a lone
number after "BP" bind back to an earlier "sugar" - found via a garbled pa
transcript). Punjabi ASR round-trip on Bhashini-TTS audio: "ਸ਼ੂਗਰ 140" and
"ਬਲੱਡ ਪ੍ਰੈਸ਼ਰ 120 ਓਵਰ 80" exact; "ਤੀਹ ਬਟਾ" slurred by the synthetic voice.
Hindi/Punjabi copy needs a native-speaker review before any user study.

Bugs the browser E2E caught (all fixed before commit):
- Language flip-back: quick pa->hi->en switches ended in Punjabi - a late
  preferences answer overrode the fresh choice. Fix: the browser's cookie
  always wins; the account language only initialises a browser without one
  (new device); saves serialised in a module-level chain. Covered by a new
  E2E step (save pa, clear cookie, sign in again -> Punjabi).
- Voice E2E had never really run: the spec passed
  --use-fake-device-for-media-capture, which Chromium silently ignores (the
  switch is -media-stream), so the REAL laptop mic was recorded -> silence
  (probe showed track label "Microphone Array", peak 0). Fixed; the voice
  flow now passes end to end through live Bhashini.
- Pre-existing lint error: profile form setState-in-effect -> seeded child.

Tests (local, gitignored): review_api.py 45/45 (real Neon Auth JWTs:
semantics, cleaning, ownership 404s, 409 stale, append-only audit counts,
predictions flip nonlab<->lab as cholesterol is confirmed/rejected/corrected,
FK cascade); prediction_cases.py all green (+16 hi/pa parser cases);
prediction_api.py all green (language hi/en/pa/invalid); bhashini_smoke.py
24/24 live incl. Punjabi; frontend tsc + eslint (0 errors) + production
build; tests/run.py 13/13 - auth chain + Playwright app.spec and
predictions.spec on mobile and desktop (language screen, switcher, verify
flow, new-device language sync, voice via Bhashini).

## 2026-09-18 - LOINC normalisation, trend charts, doctor summary

Owner call: deployment and evaluation deferred; work the rest. Squash-merge
"to staging for both repos" not done: this project is one repo with only a
main branch (no staging, no second repo) - flagged back to the owner.

LOINC (app/loinc.py, loinc-map-v1): 54 tests, every code verified against
the NLM Clinical Tables LOINC API (code + long common name). Findings while
verifying: 1989-3 is 25-OH vitamin D3 only - Indian reports print total D,
so 62292-8 (D2+D3) is used; eGFR codes are formula-specific (MDRD /
CKD-EPI / CKD-EPI 2021) and reports rarely name the formula, so eGFR stays
unmapped rather than guessed. Token matcher, specific-first ordering,
exclusions (ratios, urine, absolute counts, CA-125, UIBC, reverse T3...);
differential counts only when printed in %. Unit folding + molar-mass
conversions; unknown units refused. Code stored at insert (analytics) and
recomputed at read from the CHECKED name, so corrections regroup values.

GET /trends: series per code across reports, checked values only, date
order, printed range converted + flagged, plus unchecked / unmapped /
skipped-unit counts. Frontend: Recharts 3.10.1 cards with shaded printed
range, hollow-diamond out-of-range markers (dataviz validator: sage vs amber
CVD dE 4-6 -> shape + text label carry the flag), tooltip, table view,
category filter, "N values waiting to be checked" prompt. /doctor: printable
summary from checked values; Doctor tab/tile live (no "coming soon" left).

Bugs caught by looking at renders / E2E: y-axis ticks were padded-domain
decimals (17.78/14.02/11.02) -> round ticks; single-result cards stretched
to the chart card's height -> grid items-start; PRINT in dark theme rendered
black-on-charcoal and on paper would print cream text on white -> print
always uses the light tokens (asserted in E2E via the computed tokens; the
minifier prints #fff for #ffffff).

Tests (local, gitignored): loinc_cases.py ~150 checks (95 real Indian lab
names, 27 must-not-map look-alikes, unit folds, conversions); trends_api.py
26/26 (two labs, mg/dL vs umol/L creatinine on one series, conversion of
value and range, flags, correction regroups, rejection removes, isolation);
review_api.py all green; prediction_cases.py all green; e2e_api.py 103/103
(fixture rows now LOINC-coded); tests/run.py 13/13 - Playwright now also
uploads a second lab's report and checks the two-point haemoglobin line,
corrected WBC, table view, category filter, the doctor summary and its print
mode (chrome hidden, light tokens under a dark theme).

## 2026-09-23 - Prod migrations applied; Hindi/Punjabi copy reviewed

Neon prod branch was at 6cfe744d2f28; applied 126c56a9e6da (prediction
layer tables) and 87f0866db7f3 (item_reviews, user_preferences) - both
additive, no data changes; prod now at head. Owner reviewed all Hindi and
Punjabi interface text and signed it off - the native-speaker pass noted
in PLAN.md section 9 is done.

## 2026-09-23 - Plain-language explanations: vetted glossary + grounded assembly (PLAN section 10)

The last unstarted core item. Decision recorded in PLAN section 10: no LLM
anywhere in the explanation path - the overview forbids free generation and
only ever reserved the LLM for "assembly", which a deterministic template
does with zero hallucination risk and zero quota.

Glossary (backend/app/glossary, glossary-v1): 54 entries = every code in
the LOINC catalogue, six fields each (name, what, why, high, low, affects),
en/hi/pa. Method: fetched the MedlinePlus lab-tests index, mapped every
catalogue test to its NLM page (36 pages), pulled the article text, wrote
the English in-house from it, then a second strict pass dropped 50 fields'
worth of statements that came from general knowledge rather than the cited
page (README rule: every statement traces to its citation). Two Indian-
context additions (dengue under platelets, Gilbert under bilirubin) cite
their own MedlinePlus pages. Rules: never a diagnosis, no numbers or
thresholds (only "the range printed on your report"), no advice. Hindi and
Punjabi translated in-house by subagents from the final English with a
per-field script/length/NFC validator; owner native-speaker review pending.
Loader validates at import (every code x every language, no empty field, a
MedlinePlus source per code) so a broken glossary stops the API.

Assembly (app/explain.py): explanation = glossary entry + the value's own
checked fields + plain arithmetic against the printed range. GET
/reports/{id}/items/{item_id}/explanation returns the description for any
mapped value but the comparison + high/low paragraph ONLY once the value
is confirmed or corrected (rejected/unreviewed -> description alone);
unmapped checked name -> 404, superseded page read -> 409. GET /glossary
serves the whole glossary per locale. Frontend: "What does this mean?" on
every mapped value (gated panel, printed-range sentence, matching
paragraph, "only your doctor can say what this means for you", named
MedlinePlus source links), "About this test" on trend cards, /glossary
browse page (search + body-system filter), links from Home and Trends.

Fixed on the way: parse_number read "1,50,000" as 1.5 (comma -> decimal
point); now recognises Indian/Western thousands grouping and keeps decimal
commas - this fed trends, predictions and the new flag. Found via the new
suite's "1,50,000" case. Also: the glossary schemas were inserted above
the Locale alias (NameError at import) and reports.py missed the glossary
import (500 on the endpoint) - both caught by the API suite before any
commit.

Tests (local, gitignored): glossary_api.py 37/37 (content in 3 languages,
ordering, sources, the verify-before-explain gate, grouped numbers, code
follows the checked name incl. 404, hi/pa text, ownership, 409);
review_api / trends_api / prediction_api ALL OK; e2e_api 103/103;
loinc_cases, prediction_cases (123), parser_cases (72/72) all green;
frontend tsc + eslint (0 errors) + production build; tests/run.py 13/13 -
Playwright now checks the gate before/after "Looks right", the high
paragraph on bilirubin 9.42 vs 0.30-1.20, About this test on a trend card,
the glossary page (54 tests, search, Hindi). Two spec fixes on the way:
haemoglobin cites two pages so identical link names were ambiguous (links
now carry the page name - also better for screen readers), and the search
filter had to be cleared before the Hindi count check. Docker image
rebuilt and running on the new code.

## 2026-09-25 - Anonymisation before external AI calls + consent screen (PLAN section 11)

Scoped to what actually leaves the server: the image of a scanned page
(Gemini) and a voice clip (Bhashini). Digital PDFs, explanations, trends
and predictions never call anything, and the notice says so.

Anonymisation (app/redact.py, redact-v1): the engine only ever receives
a masked copy of the page. RapidOCR (pip, CPU, models inside the wheel,
opencv-python-headless via a uv override so the Docker image needs no
libGL) lists every printed line with its box, about 6 s a page; rules
flag identifier lines (patient/name labels, honorific + name, age/sex,
UHID/reg/lab/bill ids, referrer, mobile/phone/e-mail/Aadhaar shapes,
address, ward/bed) and a bare label takes the nearest box to its right
plus continuations, stopping at the next column. Lab name and report
date are kept on purpose. Weak rules (place words, ward/bed) never beat
a line that looks like a result, so no test row can vanish. Fail closed:
an OCR error fails the page, never sends the original. Masked PNG cached
by the original's image_sha256 under data/sent/, audit (boxes in 0-1000
space + reasons) on pages.redaction and in GET /reports/{id};
GET .../pages/{i}/image?sent=true serves what left.

Consent (app/consent.py, consent-v1): user_preferences.consent_version /
consent_given / consented_at (migration 9ee934f81a5f, applied to dev and
prod). Versioned so a changed notice re-asks; "Not now" is recorded too.
Enforced server-side: extract_report() leaves scanned pages pending
without it (auto-extract included), POST /extract is 403 when a scanned
page would be sent (digital re-parse still 202), POST /vitals/voice picks
local Whisper instead of Bhashini. POST /preferences/consent refuses an
outdated version (409).

Frontend: /consent screen after the language screen (plain language in
en/hi/pa: what is sent and to whom, the single purpose, masking with a
drawn example and its limits, what never leaves, not medical advice, the
choice), ConsentGate in the app shell, upload disclosure + no-consent
note, report panel offers "Read the notice and decide" instead of the AI
read, "Show what was sent" toggle with the masked-detail count on every
sent page, Speak says whether the clip leaves or stays, Profile shows the
answer with "Change your answer". Hindi/Punjabi copy written in-house;
owner native-speaker review pending as before.

Tuning on the way (tests/redact_cases.py drove it): the first row
extension took the whole row and lost "Report Date" next to "Address";
a weak word in a name-only OCR box ("Bed Side Glucose") took the result
column; "ph" matched urine pH; "colony" would have masked a colony count;
"Ph." was not matched because of a trailing word boundary. Final: bare
labels only take the nearest box, weak rules narrowed, 86/86 including
12 real benchmark pages with no result row or test name masked and a
synthetic page whose identifiers are unreadable afterwards with all 9
test rows intact. Visual check of the masked bench page: patient, bill,
ref-by, ward and verified-by rows black, values and date untouched; the
pathologist's stamp name survives (no label, no honorific) - the stated
limit.

Tests: consent_api.py 27/27 (answer flow incl. 409, worker gate under
AUTO_EXTRACT, endpoint 403, digital 202, voice local, audit + sent image,
ownership, withdraw). e2e_api 102/103 first run - the one failure was the
quota phase waiting 10 s for a page whose first send now includes the OCR
pass; wait widened to 40 s, re-run 103/103. review_api had one stale
expectation (the whole /preferences body == {locale: null}; it now
carries the consent block) - fixed, ALL OK; trends_api, prediction_api,
glossary_api ALL OK. Frontend tsc + eslint (0 errors) + production build
from a clean .next. Docker image rebuilt; RapidOCR verified inside the
Linux container (headless cv2, no libGL). Migration applied to dev and
prod.

Also today, on the owner's request: the language switcher is a custom
menu now (button + listbox styled like the app, each language in its own
script with "Language" in that language underneath, keyboard: arrows /
Enter / Escape / Tab, closes on outside click) and on the sign-in pages it
sits top-right next to the theme toggle instead of floating at the left
as a native <select>. Playwright picks a language through the menu now
(chooseLanguage helper) instead of selectOption.

Two hours lost to local plumbing, worth recording: THREE backend servers
from earlier sessions were still listening on port 8000 (one on 0.0.0.0,
one on [::1]) - the browser resolved localhost to the old one, which
still served the old /preferences shape, so the consent gate never fired
while every API suite (on 127.0.0.1) passed. Before a browser run: netstat
for :8000, kill every listener, then start the one backend. Also: start
that backend WITHOUT ASR_ENGINE=stub (the stub echoes raw audio bytes as
the transcript, so the voice step of predictions.spec finds nothing); and
the "Show what was sent" toggle is absent on a cache-by-hash read (the
bytes never left for that page), which the desktop run hits after the
mobile run read the same fixture - the spec now branches on the "from an
identical page read earlier" note. Browser E2E (tests/run.py) 13/13 - the consent screen after the language screen, "Not now" then the upload note and the "Read the notice and decide" panel, agree from there, the AI read, "Show what was sent" with its caption, the profile card, the Speak line, the custom language menu on every switch.

## 2026-09-25 - Speed, layout, skeletons, in-flight work, custom language menu, demo reports

Owner feedback after trying the consent build: switching screens lost
work in progress, spinners everywhere, content pushed to the left with an
empty right half, big layout jumps between tabs (Trends, Doctor), the
report page cluttered on the phone, and "BP is 80 and 125" not picked up
by Speak. Plus a request for 5-10 detailed hypothetical reports for demos.

Root cause of most of the "broken" feel was latency, not layout: every
API call took 1-3 s. Measured: Neon is ~260 ms per round trip from here,
and a GET cost ping + BEGIN + SELECT + ROLLBACK = 4 trips; via
`localhost` the browser first tried ::1, where nothing listened, and lost
~2 s more per call. Fixes (backend): pre-ping only for connections idle
> 20 s; GET endpoints on an AUTOCOMMIT view of the same pool
(`get_read_session`); joinedload for page -> report hops; the predictions
endpoint's three per-condition lookups became one DISTINCT ON query;
`python -m app` now binds 127.0.0.1 AND ::1 (two pre-bound sockets - a
single "::" bind is IPv6-only on Windows). /reports 3.1 s -> 0.5 s via
localhost; /health 1.2 s -> 0.8 s; trends 4.2 s -> ~1.5 s.

Voice: `_BP_LOOSE` pairs "80 and 125" / "120, 80" / "130 और 85" next to a
BP keyword, larger number = systolic; prediction_cases +4, all green.

Frontend: `Page` / `PageHeader` / `Section` on every screen (reading vs
wide widths, centred), `scrollbar-gutter: stable`, skeleton components
replace every spinner (rows, cards, text lines - the Doctor page keeps its
header while the sheet loads), the report page caps the page image to
60 dvh on phones so the values list is one scroll away and the header no
longer wraps badges into the metadata, precaution cards wrap the band
under the title instead of squeezing it, the wordmark no longer wraps on
narrow phones. In-flight work: uploads are a keyed mutation shown in an
activity bar under the header (with Open once done), and the Upload
screen no longer navigates a user who already left; the last Speak result
sits in a module store (voice-store.ts), written by the mutation's
onSuccess, so leaving mid-processing and returning shows what was heard.
Language switcher: custom listbox top-right next to the theme toggle
(done earlier today, part of the same feedback).

Demo reports (`demo/`): make_reports.py draws nine reports with pymupdf -
Ramesh Kumar (prediabetes found, worse, then improved, across two labs),
Simran Kaur (iron-deficiency anaemia recovering), Harjeet Singh (kidney
disease progressing, new diabetes), a phone photo of one report for the
masking path, and a dengue panel with a qualitative NS1 row. `--check`
parses them exactly as the app does: 9/9 files, every row found and
mapped to a LOINC code. Masking on the photo: name, UHID, age/sex,
referrer, mobile, address painted over; lab name and dates kept.

Tests: e2e_api 103/103, review_api / trends_api / prediction_api ALL OK
on the read-session code (glossary_api, consent_api ALL OK);
browser E2E 13/13 (stub extractor: Gemini was answering 503 during the
run; the first attempt also caught Page dropping data-testid, now forwarded). Docker Desktop kept exiting on this machine
(daemon pipe gone twice mid-session); the image was rebuilt and RapidOCR
verified inside it, but the container is not the running backend - the
dev `python -m app` on 8000 is, with real engines.

## 2026-09-26 - Impossible values and report deletion (PLAN §7c)

Owner call: B-E of the remaining list (docs, deploy, evaluation, thesis)
stay with the owner; A (product) continues, starting with report deletion
and flags for impossible values, done properly with tests.

Impossible values (`app/plausibility.py`, `plausibility-v1`): a possible
span for all 54 catalogue tests, far wider than any reference range -
misreads and unit slips, never real extremes - checked on the value
converted from its printed unit (140 g/L passes, 140 g/dL does not), plus
backwards printed ranges and BP pairs that cannot be real. Items carry
`review.check`; confirm/correct into a flagged value is 422 `implausible`
unless `keep_unusual` (stored as `item_reviews.kept_unusual`, migration
4d1c7a2e9b10, applied to dev); confirm-page skips flagged values
(`needs_look`); kept impossible values stay out of trends
(`skipped_unusual`), predictions and the explanation's high/low; POST
/vitals refuses impossible readings, voice candidates are flagged.
Found on the way: "BP 300/20 and sugar 110" logged sugar 300 - the voice
parser handed a lone number next to "BP" to the next keyword along. Fixed;
a BP pair said after "BP" is always a BP candidate now (flagged if it
cannot be real). Two old parser cases that expected such pairs to vanish
silently were updated to the new behaviour.

Report deletion: `DELETE /reports/{id}` - one cascading statement, files
removed only when no other report shares the content-addressed bytes, 409
while a page is being read or the report ingested (stranded work does not
block). Two statements to Neon (was ~8, 3.1 s -> 1.6 s). UI: Delete report
at the foot of the report page, confirmation, one-time notice on the list.
The browser test caught CORS refusing DELETE (shown as "offline") - fixed.

Tests: plausibility_cases (pure) ALL OK; delete_plausibility_api (new, real
server + dev DB) ALL OK; e2e_api 103/103; review, trends, prediction,
consent ALL OK; glossary_api ALL OK after its '7,3 per cumm' WBC case was
given a plausible unit (the old premise is now refused, as intended);
prediction_cases ALL OK; browser E2E: app + predictions specs 4/4, new
checks spec 2/2 (mobile + desktop). Not done: the prod migration (blocked
for owner approval); risk_assessments audit rows are kept on delete.

## 2026-09-26 - Report deletion is a soft delete (owner decision)

Owner: "delete should be soft delete only - a column is_deleted turned
true". `reports.is_deleted` (migration 7b3e5f1c2a84); DELETE /reports/{id}
now only sets it (one UPDATE ... RETURNING, 409 rule unchanged, 1.1 s) and
erases nothing - rows and files stay. Every read filters it out: the owner
filter on every report query in api/reports.py, trends, prediction inputs,
the recovery sweep and the extraction worker (a report deleted after
queueing sends nothing). unique(user_id, sha256) became a partial unique
index over live reports, so the same file uploads again as a new report.
The confirmation no longer says "removed for good": it leaves your reports,
trends, precautions and summary, and cannot be brought back from the app
(en/hi/pa). Migration 4d1c7a2e9b10 applied to prod on the owner's go-ahead.

Tests: delete_plausibility_api rewritten for soft delete (404 everywhere
after delete, rows/files kept, re-upload makes a new report beside the
deleted one, a third upload finds the live copy) ALL OK; e2e_api 103/103;
review, trends, prediction, glossary, consent ALL OK; browser checks spec
2/2 (mobile + desktop).

## 2026-09-27 - Adding a missed value; backup extraction model

Owner: finish the remaining product items (A) one by one, committing as we
go. Docs, deploy, evaluation and thesis (B-E) stay with the owner.

Adding a missed value (bc1e03b): POST /reports/{id}/pages/{index}/items
appends a user-typed row to the page's current read (added_by_user, box
null - migration 2f6a8c4d1e57, applied to dev and prod) with a confirmed
review, so every consumer handles it unchanged; same impossible-value rule;
409 on an unread page; never in the payload, so cache-by-hash copies never
carry it (tested with a second user). UI: "Add a value the list missed"
under each page's values, "Added by you" badge, no box on the page.
add_value_api (new) ALL OK; browser add-value spec 2/2 (mobile + desktop).

Backup extraction model: app/extract.py tries gemini-3.7-flash, then
gemini-3.5-flash (EXTRACT_FALLBACK_MODEL) when the one before errors after
its retries, fails the contract, or is out of daily quota; own ledger rows,
masked once, the read records its model. Benchmark (same 12 pages, v2,
norm1000; vlm/run_bench.py gained --tag): 3.5 recall 0.992 / grounded
1.000 / 11 of 11 valid / 32 s a page; 3.8 recall 0.982 and a 429 after 6
pages; 3.7 unchanged 0.992 / 0.985 / 12 of 12 / 7 s. One live call through
the backend engine: 22 s, one reversed box that the contract rejects - the
backup raises the odds, it does not bypass the referee. Found by the new
fallback_api test: a rollback after a spent quota expired the page and the
next log line crashed the task (MissingGreenlet), so "every model out of
quota" only looked right by accident; the page is reloaded now and no
server log shows the crash. fallback_api (new, stub engines: STUB_FAIL,
STUB_FALLBACK_MODEL) ALL OK; e2e_api phases A B C D G 48/48 on the fix;
full regression before it: e2e_api 103/103, review, trends, prediction,
glossary, consent, delete_plausibility ALL OK. Same provider and key on
purpose: no new data processor, so the consent notice is unchanged.

2026-09-27 - Committed the backup-model benchmark runs (vlm/eval/results/
bench-gemini-v2-3.5-flash, -3.8-flash) that back the vlm/README.md 5c table.
Part A (product) is complete; the rest is owner work and parts B-E.

2026-09-27 - Owner: deleted reports must never come back from the API (checked:
every report, item, trend, prediction and recovery query already filters
is_deleted; risk_assessments audit rows are never returned). Consent notice
v2 (consent-v2): deleting a report removes it from the app; erasing all data
is an account-deletion request to us - every user is asked again.
Voice in Hindi/Punjabi found nothing or the wrong thing (owner live tests):
"बीबी" and "ਬੀ ਪਿਹੜਾ" were not BP keywords, "100 ਛਿਆਸੀ" (half-ITN) was
not 186, and the BP numbers had words between them ("ਥੱਲੇ ਵਾਲਾ"). Parser now:
BP spellings as Bhashini writes them; Hindi/Punjabi number words 0-99 +
सौ/ਸੌ/डेढ़/ढाई compounds -> digits, a unique one-letter near miss counted
(ਛੇਹਤਰ = 76), a number glued to ਬਟਾ un-glued (ਤੀਹਟਾ); a BP keyword takes the
next two numbers after it up to the next vital keyword. A garble that stays
ambiguous (ਛਿਆੀ = 86 or 46) comes out as 100/100, which the plausibility
check flags so the user records again. prediction_cases 142 OK (13 new),
plausibility_cases OK, live Bhashini smoke ALL OK (the pa clip now also
yields BP 130/85 and pulse 76, both actually spoken).

## 2026-09-27 - PLAN open items

Marked the structure decision done: the code is feature-driven
(frontend/src/features/, backend/app/ modules by concern). Remaining open
items (README, VLM deploy, object storage) belong to parts B-E.

## 2026-10-02 - Account deletion requests

Owner asked for a form behind the consent notice's "ask us to delete your
account", with reasons, mailed through a free provider to the GitHub email.
Built: `deletion_requests` table (migration 5d1c9e7a3b20, applied to dev),
`app/account.py` (Resend free tier mail to OWNER_EMAIL; row first, mail
after; sweep retries; withdrawal mails too), `GET/POST/DELETE
/account/deletion-request` (one open per account, 3/day), and the Profile
card under a new "Your data and account" heading, linked from the consent
notice once answered (en/hi/pa). Checked: local API cases (create, double
tap, withdraw, failed-mail retry, nothing to retract, 429, 422) and a
Playwright run on mobile + desktop (reason required, survives reload,
reply address shown, withdraw). RESEND_API_KEY still to be created by the
owner; prod migration not run yet.

## 2026-10-02 - Prod migration

Owner approved: prod migrated 2f6a8c4d1e57 -> 5d1c9e7a3b20
(deletion_requests); prod head is now 5d1c9e7a3b20. RESEND_API_KEY still
to be created by the owner.

## 2026-10-20 - Walkthrough video: script and storyboard

Owner asked for a 15-20 min captioned walkthrough video (no voiceover,
no music), demo plus code explanation, desktop and mobile. Decisions:
recorded on the local setup only (Next :3000 -> FastAPI :8000 -> Neon dev
branch) with a fresh Playwright Chromium profile; demo accounts seeded on
dev from the invented `demo/reports` (persona Ramesh Kumar: 01 and 02
pre-checked, 03 and the 08 phone photo uploaded on camera, 1-2 Gemini
requests); voice clips made with neural TTS in Hindi, Punjabi and English
and fed to Chromium as the microphone, captions romanized as spoken.
Voice lines use vitals only, because voice logging does not handle
medicines (the Home tile copy "sugar, BP or medicine" overstates it -
raised with the owner). Style baseline: Screen Studio/capptivo-like inset
footage with click-driven zoom, composed in Remotion, finished with
ffmpeg. Script v1 (~18:30, 11 chapters incl. 11 code scenes and the
benchmark numbers) is in `video/SCRIPT.md`; `video/` is kept out of git
(.git/info/exclude) for now. Waiting on owner approval and title-card
details.

## 2026-10-20 - Walkthrough video: production setup and app fixes found by rehearsal

Owner approved script v1 with changes: title-card details from the
submitted synopsis (Yadav Kumar Rana, GU-2022-3004, guide Mr. Deepak
Kumar, SCS, GNA University), numerals in captions, app fixes allowed
before recording. Script v2 adds a coverage matrix against the synopsis'
11 objectives and a risk table.

Pipeline (all local, under `video/`, out of git): demo accounts seeded on
the Neon dev branch through the real auth chain and API (`seed/seed.py`,
`seed/reset.py`); voice clips from Bhashini TTS, each round-tripped through
the app's own BhashiniEngine + parse_vitals before use (4/4 exact:
hi 140 + 130/85, pa 128/82 + 84 kg, en 132 + 138/88, en 300/20 + 110);
Playwright takes in a fresh headless Chromium on a `next build`
production server, captured with the CDP screencast at true 2x
(`--force-device-scale-factor` is needed, or frames come out 1x) plus an
event log driving the edit; Remotion 4.0.537 for the composition.

Findings from the dress rehearsals, fixed and pushed:
- Speak tile promised medicine logging (76633cc).
- A duplicate upload never told the user: the note was set and the page
  navigated away in the same tick; the activity bar now says it (841a1f1).
- The doctor summary printed with page 1 mostly blank because every
  section was break-inside: avoid and the test history is longer than a
  page (e3bcd70). PDF generation dropped from 228 s to 0.25 s with it.
Noted, not changed: no header link to Profile once the profile is full.
Chrome's fake microphone loops its file, so mic clips are padded with
silence; Gemini 3.7 Flash hit an httpx ReadError once and the backup
model read the photo (35/35 values, 15 details masked).

## 2026-10-21 - Walkthrough video: final recording and render

All 9 takes recorded on the demo account in one run (exit 0). The photo
take spent 223.8 s waiting on Gemini; the cut removes it. The take's
delete step left a pending deletion request on the demo account, withdrawn
afterwards (204); final demo state is reports 01-03 with waist 92.
Final render: Remotion at 1920x1080, CRF 18, 5 workers (6 risked running
out of RAM with ~3 GB free), 47 min. Output `video/out/sehat-sathi-walkthrough.mp4`:
15:38.7, 28,161 frames at 30 fps, 311 MB, no audio content by design;
captions also as `sehat-sathi-walkthrough.srt` (85 cues). Contact sheet
at 30 s steps checked: title, problem, architecture, all demo chapters,
11 code scenes, benchmark and limits cards render as in the draft.

## 2026-12-03 - Health check and one-click launchers

Checked the project still runs: `uv sync` clean, backend `/health` 200
(env dev, auth jwt), Neon dev DB reachable (21 reports, alembic at head
5d1c9e7a3b20), frontend on Next 16.3.4 serves `/auth/sign-in` (200) and
redirects signed-out `/` there; protected API answers 401 without a token.
Added launchers at the repo root, modelled on CyberShield's:
`run_windows.bat` (double-click) and `run_mac.command` (macOS Finder /
Linux). Both check for uv, npm, `backend/.env` and `frontend/.env.local`,
refuse if 8000/3000 are already taken (stale-server trap from the backend
README), run `uv sync` and a first-run `npm install`, start both servers,
wait for health, and open http://localhost:3000. Windows opens one window
per server; macOS runs both in one Terminal and stops them on Ctrl+C or
close. `.gitattributes` pins CRLF for .bat and LF for .command/.sh.
Verified on Windows end to end (both 200, launcher exit 0) and the busy-port
guard (exit 1); the macOS script is syntax-checked only (`bash -n`).

## 2026-12-03 - Full local test run; upload never opened the report in dev

Ran every local suite against current main. Offline cases: parser 72/72,
redact 86/86, loinc, plausibility, prediction, deletion-request all OK.
API suites (own servers on :8123, real Neon Auth users, stub engine):
e2e_api 103/103, review, trends, glossary, consent, prediction, add_value,
delete_plausibility, fallback all OK. Frontend lint 0 errors (2 known
warnings, both deliberate), `tsc --noEmit` clean.
Browser suite (`frontend/tests/run.py`, backend swapped to stub for the
run): auth chain 12/12, but 6 of 10 Playwright tests failed - every one
that uploads. POST /reports answered 201, the page stayed on
/reports/upload. Cause: the `mounted` ref in upload-form.tsx (b427a65)
was cleared in the effect cleanup and never set back, so under dev Strict
Mode (mount -> cleanup -> mount) it stayed false and the post-upload
`router.push` was skipped. Production builds were unaffected, but the
launchers run `next dev`, so it hit every local user. Fix: set it true in
the effect body. Rerun: 10/10 Playwright on mobile + desktop, run.py
13/13, cleanup removed every e2e user/report.
Runner notes (test harness, not app): the backend case scripts need
`PYTHONPATH=.` and `PYTHONIOENCODING=utf-8` on Windows, and
deletion_request_cases.py needs a selector event loop (psycopg async).

## 2026-12-04 - Demo accounts, a live Gemini read, the model ladder, demo guide

Demo accounts: only ramesh.demo / ramesh.rehearsal carried data (one story).
Seeded three more on the dev branch through the real auth chain and API
(`video/seed/seed_personas.py`, local): simran (anaemia, 2 reports, 29
values, 12 vitals, pa), harjeet (kidney + new diabetes, 37 values, 18
vitals, hi), aarav (dengue, 8 values, 6 vitals). Harjeet's 2nd report is a
new phone photo of report 07 (`demo/reports/10_...jpg`) so the AI path
runs for real on an image the hash cache has never seen.
Live read: the first attempt failed on both models - gemini-3.7-flash and
3.5-flash answered 503 "high demand" (also on a 5-token text prompt) or
dropped the connection (httpx ReadError); key and model list fine. The page
went `failed`, nothing guessed. ~1 h later: 3.7 failed again, 3.5 read the
masked page (16 regions masked) in 62 s: 19 items, contract-valid, all 18
lab values equal to the PDF's text layer, 0 missed, 0 invented, remark as
a note. Two seeding-script races fixed (old `failed` status read before
the worker picked the page up).
Model ladder: `EXTRACT_FALLBACK_MODEL` now takes a comma-separated list,
default 3.5 -> 3.8 -> 3.6 after the 3.7 main, each on its own 20/day
ledger row (3.6 unbenchmarked; the contract still judges it). Probe at
the time: 3.6/3.8 timed out, 3.5-flash-lite rejected our request (400,
likely thinkingConfig) so it is not on the ladder. fallback_api green.
Demo guide PDF (5 pages: start, accounts, VLM, tuning/challenges, fallback,
capability, differences, Q&A) built from `demo-guide/` (local only - it
carries the demo passwords).
