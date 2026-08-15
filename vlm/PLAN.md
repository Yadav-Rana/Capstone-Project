# VLM Module Plan

> Role in the system: the **open-weight extraction engine** — privacy-first fallback and quota overflow for the Gemini hot path (see root `PROJECT_OVERVIEW.md` §4).
>
> Status (2026-08-15): steps 1–6 done — contract v1, prompts v1+v2, and all **three engines benchmarked on the same 12 stride pages with the same referee**: 3B local (recall 0.60 v1 / format-blind at v2), 7B Kaggle (recall 0.944, grounded 0.985, 10/12 valid), Gemini 3.7 Flash (recall 0.992, grounded 1.00, 12/12 valid). Discovered en route: the Gemini free tier is now **20 requests/day per model**, which flips the routing story — open-weight engines carry volume, Gemini is the precision path. Remaining threads: finish the Gemini v1 control after quota reset; handwriting probe through the 7B kernel. Process record: `../logs/worklog.md`.

## 1. What this module must produce

Three deliverables, in order of importance:

1. **The extraction contract** — one versioned JSON Schema that *every* extraction engine (Gemini, local 3B, ZeroGPU 7B) must return. The backend and DB schema are built against this contract, never against a specific model. This is the most important artifact in the module.
2. **Local dev engine** — Qwen2.5-VL **3B @ Q4** via Ollama on the owner's PC (8 GB RAM, no CUDA → 3B is the ceiling). Purpose: prove plumbing, prompts, and contract cheaply and offline.
3. **Cloud engine** — Qwen2.5-VL **7B as a Kaggle GPU kernel** (originally a HF ZeroGPU Space; Gradio Spaces went PRO-only 2026-08-14, `space/` scaffold kept). Purpose: real quality at ₹0. Note: the cloud engine runs **transformers, not Ollama** — Ollama is only the local runtime. Same contract, same prompts.

## 2. The extraction contract (v1 sketch — finalize before any install)

```jsonc
{
  "contract_version": "1.0",
  "page": { "index": 1, "source": "scan|photo|digital", "lab_name": null, "report_date": null },
  "items": [
    {
      "kind": "lab_test",             // lab_test | medication | vital | note
      "name": "Hemoglobin",
      "value": "13.2",
      "unit": "g/dL",
      "ref_low": "13.0",
      "ref_high": "17.0",
      "box": [x0, y0, x1, y1],        // REQUIRED — no box, no item (hallucination gate)
      "confidence": 0.0-1.0,
      "raw_text": "Hb 13.2 g/dl (13-17)"
    }
  ],
  "item_count_claimed": 12,           // model's own count — completeness audit input
  "warnings": ["low_image_quality", "possible_handwriting"]
}
```

Rules baked into the contract: values are strings (preserve exactly what's printed — "13.2", not 13.2); every item needs a box; `raw_text` keeps the evidence; counts enable the §4a.1 completeness audit.

**Box convention (confirmed against a real engine, 2026-08-04):** the contract stores `[x0,y0,x1,y1]` as integers normalized 0–1000, top-left origin — but models return whatever *they* like. Qwen2.5-VL 3B returns raw **pixel** coordinates. Normalization is therefore an **adapter** job (image dimensions are known at call time), never a model instruction: constraining boxes to 0–1000 inside a grammar makes the model emit mangled coordinates rather than scaled ones (`[248, 1000, 540, 102]` when it wanted y=1026). See §7.

## 3. Serving architecture — one adapter, three engines

```
backend ──> VLMClient (single interface)
              ├── GeminiEngine      (hot path, free tier)
              ├── LocalEngine       → Ollama REST :11434, qwen2.5vl:3b
              └── SpaceEngine       → Gradio API on ZeroGPU Space, Qwen2.5-VL-7B
```

- Identical request (preprocessed page image + prompt) and identical response (contract JSON) across engines → routing logic (quota, privacy opt-out, overnight batch) lives in the backend, not here.
- Each engine adapter owns **box normalization** into contract space (§2). LocalEngine: divide pixel coords by image width/height ×1000. Gemini/Space conventions get confirmed the same way — one page, overlay the boxes, look at it — before their adapters are trusted.
- **Space security:** the Space stays **private**; backend authenticates with an HF token. Only anonymized images are ever sent (same rule as Gemini).
- ZeroGPU realities to design around: `@spaces.GPU` decorated inference fn, daily GPU-seconds quota, cold starts (first call after idle is slow) → Space is for fallback/batch, never the interactive hot path.

## 4. Folder structure (inside `vlm/`)

```
vlm/
  PLAN.md            ← this file
  contract/          ← schema.json + valid/invalid example fixtures
  prompts/           ← extraction prompt(s), versioned, shared by all engines
  local/             ← Ollama setup notes, model config
  space/             ← the Gradio app deployed to ZeroGPU (app.py, requirements.txt)
  eval/              ← mini-benchmark scripts + anonymized sample pages + results
```

## 5. Order of work

> Env note (2026-08-04): module venv exists — `pyproject.toml` + `uv.lock` (uv), Python 3.12, deps: pyarrow, pillow, jsonschema, requests. Run anything with `uv run python ...` from `vlm/`.
>
> Runtime note (2026-08-08): Ollama is installed per the D-drive policy (app `D:\apps\Ollama`, models `D:\ai-models\ollama` via `OLLAMA_MODELS`). The tray app can be running while the API is **not** listening — check `http://127.0.0.1:11434/api/tags` before blaming a script; if it fails, kill `ollama app` and start the server again (it must inherit `OLLAMA_MODELS`, or it will re-download blobs to C:).

1. **Contract v1** — ✅ done (2026-08-04): `contract/schema.json` (JSON Schema 2020-12, strict) + `contract/validate.py` (schema + semantic gates) + 2 valid fixtures hand-labeled from real pages (printed Shree CBC, handwritten Sugam grid) + 4 invalid fixtures each breaking one rule — all passing/failing as intended. Box convention decided: `[x0,y0,x1,y1]` ints normalized 0–1000, adapters convert per engine.
2. **Prompt v1** — ✅ done (2026-08-04): `prompts/extract_v1.md`, sent verbatim by all engines (parity requires identical prompts). Two-pass count-then-extract, box-mandatory ("no box, no item"), transcribe-never-normalize, never-guess-a-value, handwriting → low confidence + warning. Versioning rule in `prompts/README.md`: shipped prompts are frozen once benchmarked — changes go to v2.
3. **Local 3B up** — ✅ done (2026-08-04): Ollama 0.32.5 at `D:\apps\Ollama`, models at `D:\ai-models\ollama` (`OLLAMA_MODELS`), `qwen2.5vl:3b` pulled. Runner: `local/run_extract.py` (plain/json/schema modes, `num_ctx: 8192` — default 4k overflows). Findings on the 2 fixture pages: printed text transcribed with zero digit errors (all 7 hand-labeled values exact); handwritten grid = near-total failure (1/9 items, as expected → 7B/Gemini territory); boxes come back in **pixel space, not 0–1000** — coarse row pointers, fine for the hallucination gate, adapter must normalize (schema-grammar clamping mangles coords, never force it). Schema mode fixes all structural issues; remaining failures are semantic. 9–15 min/page on CPU — correctness rig only.
4. **Mini-benchmark** — ✅ done (2026-08-10): `eval/benchmark.py` (resumable runner; relaxed grammar → adapter → validation) + `eval/score_benchmark.py` (no-model scorer: text-grounding, mined-pair recall, leak/completeness rates) over 12 stride-sampled pages. Baseline: `value_grounded_rate 1.00` — 3B invents nothing — but `items_with_a_value_rate 0.61`, `mined_pair_recall 0.60`; 3 contract-valid / 7 schema-fail / 2 parse-fail (repetition loops exhausting `num_ctx`). Two contract holes (empty/placeholder values) found by real output and closed with fixtures. Run policy: 2–3 pages per invocation (`--limit` default 3) — full 12-page sweeps take ~2 h on CPU.
   - **4b. Prompt v2 + `num_ctx` experiment — ✅ done (2026-08-14).** v2 (`prompts/extract_v2.md`) adds an item definition + explicit NOT-items list, value-holds-nothing-else, ref splitting, null-never-`""`, boxes documented native pixel space. Findings, all from cheap 2–3-page runs:
     - **The repetition loop is v1's missing item definition, not context size.** Controls on both loop pages: v1+16k on train_01042 still loops to parse-fail (11,396 tokens); v1+16k on train_01467 converges but emits 45 empty-value line-transcriptions — zero values. v2+16k on the same pages: train_01467 → all 15 tests, 15/15 values exact vs GT; train_01042 → 4 clean items, values exact.
     - **v2 needs `num_ctx` 16384** — its longer prompt starves the output budget at 8192 and dense pages truncate mid-JSON (which made v2@8192 score *below* v1: recall 0.409). Deconfounded at 16k on the same 3 stride pages: **recall 0.818 vs v1's 0.591**, dec-cov 0.792.
     - **3B cannot follow v2's format rules**: unit leaks into value on ~half of valued items, `kind` collapses to `medication`, ranges crammed unsplit into `ref_low`, junk empty-value header items on dense pages (the NOT-items list is ignored), `value_grounded_rate` slips 1.00 → 0.974. 0/3 contract-valid → format discipline is 7B territory, exactly what step 5 tests. Config to carry forward: **prompt v2 + 16k ctx**.
5. **7B engine — ✅ done (2026-08-15), rerouted to a Kaggle GPU kernel** (HF Gradio Spaces went PRO-only, 402 on create 2026-08-14; `space/` scaffold kept for a future PRO account). Pipeline: `eval/export_kaggle_input.py` stages the same stride sample + prompts as a private Kaggle dataset → `kaggle/kernel_extract_7b.py` (thin generation-only script kernel, T4×2, fp16 sharded, greedy) → `eval/ingest_remote_results.py` replays the shared parse→adapter→validate path locally → the unchanged scorer. Environment gotchas burned through: unverified accounts get no kernel internet (phone-verify first); datasets now mount at `/kaggle/input/datasets/<owner>/<slug>` (search recursively); the default P100 is sm_60 and Kaggle's PyTorch dropped it — pin `"machine_shape": "NvidiaTeslaT4"`. Results over all 12 pages, v2+greedy: **recall 0.944, value-grounded 0.985, dec-cov 0.996, unit-leak 0.059 (3B: 0.487), 12/12 parse, 10/12 contract-valid** (fails: 6 missing `ref_high` on one-sided ranges, 1 evidence-gate catch on a section header). 7B v1 control on the same pages: grounded 0.834, empty-value transcription pathology persists (35 items/16 grounded on train_01671) → the v2 prompt matters at 7B too; the 4b verdict (prompt beats scale for format discipline, scale beats prompt for grounding+recall) holds. Box convention per overlay: 7B emits pixel coords in the **processor-resized** image (Qwen native space) — ingest replicates `smart_resize` to normalize; original-dims normalization squashes boxes to the top-left.
6. **Adapter parity test — ✅ done (2026-08-15).** `gemini/run_bench.py` (direct REST, no new deps) runs the same 12 stride pages, prompt sent verbatim, JSON mime type only (no schema near the boxes), shared adapter → validation → unchanged scorer. **Gemini 3.7 Flash v2: recall 0.992, value-grounded 1.00, dec-cov 0.984, zero unit/flag leaks, 12/12 contract-valid, 3–13 s/page** — printed pages are essentially solved; v1 control (3 pages before the daily cap; the pathology pages still pending) scored identically, so Gemini is prompt-insensitive where both Qwen engines are not. Box convention per overlay: **prompt's `[x0,y0,x1,y1]` order at Gemini's native 0–1000 scale** (`--box-space norm1000`; the `suspect_normalized` audit caught it) — three engines, three conventions, the overlay check is structural, not paranoia. Boxes are the tightest of the three engines (exact row spans). Environment findings: `gemini-2.5-flash` is 404-closed to new accounts (pinned `gemini-3.7-flash` instead); free tier measured at **20 RPD per model** (resets midnight Pacific) — see the dated correction in `PROJECT_OVERVIEW.md` §4b for the architecture consequences. Remaining: 9 v1-control pages after reset (`gemini/run_bench.py --prompt v1 --box-space norm1000`).

## 6. Test data — where it comes from (goes into `eval/`)

Three layers, in order of value:

1. **Real Indian lab reports (primary benchmark)**
   - [HF: naazimsnh02/medocr-vision-dataset](https://huggingface.co/datasets/naazimsnh02/medocr-vision-dataset) — ✅ downloaded (2026-08-04) to `eval/data/raw/medocr-vision/` (3 parquet files, ~511 MB, byte-verified). MIT-licensed, 2,462 samples: 426 real lab-report images (from the Kaggle "bajaj" HackRx dataset — Indian formats) + 1,000 handwritten prescriptions + OMR forms + general docs, each paired with extracted text.
   - ✅ Lab-report subset extracted (2026-08-04) via `eval/extract_lab_reports.py` → `eval/data/lab-reports/` — **403 images (~110 MB) + `manifest.jsonl`** pairing each image with its ground-truth text. (Parquets carry no domain labels; classified by lab vocabulary + report framing in the text — 403/426 ≈ 95%, remainder is likely hospital bills the source counted loosely.) Spot-check confirmed: real Indian reports (Shree Diagnostic Kalyan, Sugam Hospitals — one with *handwritten values on a printed grid*, ideal for the §4a.1 gates), patient info pre-anonymized with black boxes.
   - ~~Kaggle "bajaj" direct~~ — dataset went private/delisted (403 for all accounts); its images survive inside MedOCR-Vision above.
   - Owner's own 3–5 anonymized real reports — still collected; these stay the gold-label fixtures because we control ground truth.
2. **Handwriting stress set (for the §4a.1 gates)**
   - [Kaggle: Illegible Medical Prescription Images](https://www.kaggle.com/datasets/mehaksingal/illegible-medical-prescription-images-dataset) — ✅ downloaded (2026-08-04) to `eval/data/raw/illegible-prescriptions/` (129 JPGs, MIT). Worst-case handwriting for the hallucination-audit test.
   - MedOCR-Vision's 1,000 handwritten prescriptions (above) cover the volume side.
   - ~~Kaggle HackRx 2.0~~ — rejected on inspection: it's scraped social-media content for a recommendation-engine challenge, not medical reports.
3. **Synthetic reports (volume + free ground truth)** — generate Indian-style lab reports ourselves (HTML template per lab layout → render to PDF/PNG, then print-scan/photograph a few for realism). Values are known at generation time → precision/recall labels come free. This is how the 10–20-page mini-benchmark scales without hand-labeling everything.

Rejected: `davanstrien/india-medical-ocr-test` (1878 archival documents, not lab reports); RJUA-MedDQA (real patient-photographed reports but Chinese-language — wrong format universe).

Data lives under `eval/data/` which is gitignored — the repo tracks sources (this file), never the binaries. Kaggle credentials at `~/.kaggle/kaggle.json` (also gitignored).

Privacy rule: public datasets are already published, but anything from the owner's own reports gets anonymized (names/IDs cropped or masked) before entering `eval/` or leaving the machine.

## 7. Open questions

- [x] 3B local: Ollama vs llama.cpp direct? → Ollama works (0.32.5); no RAM pressure at 3B Q4 + 8k ctx
- [x] Does Qwen2.5-VL reliably emit bounding boxes at 3B? → **partially**: right rows, wrong scale (pixel coords, not 0–1000) and drifting spacing — usable as hallucination-gate row pointers, not for precise UI highlighting; precision claims move to 7B/Gemini (step 5)
- [x] JSON enforcement locally → **schema mode wins for structure** (all type/required failures gone), but never let the grammar constrain box ranges (it mangles out-of-range pixel coords) — adapter normalizes boxes from pixel space instead; semantic rules (null-value headers) still need post-validation
- [x] Sample pages — resolved differently than planned: the 403-page MedOCR subset carries its own ground truth, so it (not the owner's reports) is the benchmark set, and step 3 ran without waiting. The owner's 3–5 anonymized reports stay valuable as **gold fixtures** — our own labels, our own layouts — but they no longer block anything.
- [x] Does the confidence field carry any signal? 3B: flat 0.9. 7B (2026-08-15): near-flat — 129×1.0, 12×0.9 across 141 items, no correlation with the actual errors. Gemini (2026-08-15, final check): more dynamic range (0.7–0.99) and the lone 0.7 correctly flagged the one row half-covered by a redaction bar (train_00188 GLOBULIN) — the first real signal in any engine — but one honest flag across 139 items is nothing to gate on. **Closed: the §4a.1 gates stay on box presence + count mismatch; confidence is recorded, never trusted.**
- [ ] Handwriting path: 3B failed the handwritten grid outright (1 item of 9). The 12-page stride bench doesn't isolate handwriting — run the handwritten Sugam fixture through the Kaggle 7B kernel to decide whether 7B clears it or that page class needs its own route (human confirm / refuse-and-ask-for-a-better-photo).
