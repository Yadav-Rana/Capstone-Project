# VLM Extraction Module — Getting Started

This module is the **open-weight extraction engine** of the project: it turns a
photo/scan of an Indian medical lab report into structured JSON (tests, values,
units, reference ranges, bounding boxes). Everything is built against one
versioned **extraction contract** that every engine — local 3B, cloud 7B,
Gemini — must satisfy, so the backend never depends on a specific model.

Design and rationale live in [`PLAN.md`](PLAN.md); the dated process record is
[`../logs/worklog.md`](../logs/worklog.md). This README is just the "make it
run on a fresh machine" path, current as of step 4b (prompt v2 benchmarked).

## Layout

```
vlm/
  contract/    schema.json (the contract, JSON Schema 2020-12) + validate.py
               + adapter.py (relaxed grammar + box normalization, shared by
               every runner) + fixtures/ (hand-labeled valid pages,
               rule-breaking invalid ones)
  prompts/     extract_v1.md, extract_v2.md — sent verbatim by every engine;
               frozen once benchmarked (changes fork to the next version,
               see prompts/README.md). v2 adds an item definition +
               NOT-items list and documents boxes as native pixel space.
  local/       run_extract.py — single-page runner for the local Ollama engine
  eval/        extract_lab_reports.py (build the benchmark set)
               benchmark.py (mini-benchmark runner, resumable)
               score_benchmark.py (score results vs ground truth — no model)
               overlay_boxes.py (draw result boxes on the page for eyeballing)
               data/    ← gitignored; you download/build this locally (below)
               results/ ← per-page outputs (JSON tracked, PNG overlays not)
  space/       (step 5, not started) ZeroGPU Gradio app for the 7B engine
```

## Prerequisites

- **Windows** (paths below assume it; nothing else is Windows-specific)
- **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/)
- **Ollama** ≥ 0.32 — for the local engine
- ~4 GB disk for the model, ~650 MB for the benchmark data
- No GPU needed. On CPU (i5-12500H, 8 GB RAM) a page takes 9–15 min — the
  local rig is a **correctness tool, not a serving path**.

## 1. Python environment

```powershell
cd vlm
uv sync          # creates .venv from pyproject.toml + uv.lock (pinned)
```

Run everything from `vlm/` with `uv run python ...`.

## 2. Ollama + model

This project keeps the app, the installer, and the model blobs off C:
(see the D-drive policy in the worklog, 2026-08-04):

- program → `D:\apps\Ollama\` (installer's `/DIR` option)
- model blobs → `D:\ai-models\ollama` via the **user env var `OLLAMA_MODELS`**
  (set it *before* the server first runs, or blobs land in `C:\Users\<you>\.ollama`)

```powershell
ollama pull qwen2.5vl:3b     # ~3.2 GB
```

**Gotcha — tray vs server:** the `ollama app` tray process can be running while
the API is *not* listening. Health-check first; if it fails, kill the tray and
start the server yourself:

```powershell
curl.exe http://127.0.0.1:11434/api/tags        # should list qwen2.5vl:3b
# if connection refused:
Get-Process ollama* | Stop-Process -Force
$env:OLLAMA_MODELS = 'D:\ai-models\ollama'      # must be set or it re-downloads to C:
& 'D:\apps\Ollama\ollama.exe' serve
```

A server that answers but lists **no models** started without `OLLAMA_MODELS` —
kill it and restart with the var set.

## 3. Benchmark data (gitignored — build it locally)

The repo tracks *sources*, never binaries (`eval/data/` is gitignored).

1. Download the three parquet files of
   [naazimsnh02/medocr-vision-dataset](https://huggingface.co/datasets/naazimsnh02/medocr-vision-dataset)
   (~511 MB, MIT) into `eval/data/raw/medocr-vision/`.
2. Extract the lab-report subset:

   ```powershell
   uv run python eval/extract_lab_reports.py
   ```

   This classifies rows by their ground-truth text (the parquets carry no domain
   labels) and writes **403 images + `manifest.jsonl`** to
   `eval/data/lab-reports/` — each image paired with ground-truth text, which is
   what the mini-benchmark scores against.

Optional handwriting stress set: Kaggle
[`mehaksingal/illegible-medical-prescription-images-dataset`](https://www.kaggle.com/datasets/mehaksingal/illegible-medical-prescription-images-dataset)
→ `eval/data/raw/illegible-prescriptions/`.

## 4. Run an extraction

```powershell
uv run python local/run_extract.py eval/data/lab-reports/test_00003.jpg
uv run python local/run_extract.py --mode schema eval/data/lab-reports/test_00003.jpg
uv run python local/run_extract.py --prompt v2 --num-ctx 16384 --mode schema eval/data/lab-reports/train_01467.jpg
```

Modes: `plain` (parse whatever comes back), `json` (Ollama JSON grammar),
`schema` (contract grammar with the box range cap stripped — **fixes all
structural errors**, use it; remaining failures are semantic). `--prompt`
picks the prompt version (default v1; filenames get a `.v2.` segment so
versions never overwrite — legacy un-versioned files are all v1); `--num-ctx`
sets the context window. Parsed output goes through the adapter
(`contract/adapter.py`: pixel boxes → contract 0–1000 space) and is then
validated against the contract; the verdict is printed. Outputs land in
`eval/results/local-3b/` as `<page>.<prompt>.<mode>.json` / `.raw.txt`
/ `.meta.json`.

Expectations calibrated on real pages (worklog 2026-08-04): printed text
transcribes with zero digit errors; handwritten pages fail almost totally at 3B
(that's 7B/Gemini territory); `num_ctx` defaults to 8192 because the default
4k overflows with an image attached — but **v2's longer prompt needs 16384**
or dense pages truncate mid-JSON (worklog 2026-08-14).

## 5. Run the mini-benchmark

```powershell
uv run python eval/benchmark.py         # runs the next 3 outstanding pages (v1 @ 8192)
uv run python eval/benchmark.py --prompt v2 --num-ctx 16384   # the v2 config
uv run python eval/score_benchmark.py --dir eval/results/bench-3b-v2-ctx16k
```

The runner stride-samples pages from `manifest.jsonl` (deterministic, spans the
whole set), extracts them exactly the way a production engine would (relaxed
grammar → adapter → contract validation), and is resumable: already-done pages
are skipped, `--limit` caps pages per invocation (default 3; a page takes 5–15
min on CPU). Each `--prompt`/`--num-ctx` configuration gets its own results
dir (`bench-3b-<prompt>[-ctx<N>k]`) so runs never overwrite each other. The
scorer needs no model and re-runs free; point `--dir` at any bench dir and it
writes that dir's `report.json` with per-page rows plus aggregate rates
(grounding, recall, flag/unit leaks, decimal coverage).

Reference numbers (details in the worklog):
- **v1 @ 8192, 12 pages (2026-08-10):** `value_grounded_rate 1.00` (no invented
  values), `items_with_a_value_rate 0.61`, `mined_pair_recall 0.60`,
  `gt_decimal_coverage 0.65`.
- **v2 @ 16384, 3-page deconfound (2026-08-14):** `mined_pair_recall 0.818`
  vs v1's 0.591 on the same pages — v2 fully recovers the pages v1 loses to
  repetition loops — but `value_grounded_rate 0.974`, unit leaked into value
  on ~half the items, and junk empty-value items on dense pages. v2 **requires**
  `--num-ctx 16384`; at 8192 it truncates and scores worse than v1.

## 6. Eyeball the boxes

Models return boxes in whatever space they like (3B: **pixel coords** — the
adapter normalizes them into the contract's 0–1000 space, never the model).
Stored result JSONs are therefore contract-space; to audit them, draw them on
the page:

```powershell
uv run python eval/overlay_boxes.py eval/results/bench-3b-v1/test_00003.json
```

Writes `<page>.boxes.png` next to the result. Green = box as stored; red =
clamped or degenerate (scrambled coordinates made visible instead of silently
cropped). Pre-adapter step-3 results in `local-3b/` hold raw pixel coords —
overlay those with `--space pixel`. 3B boxes are coarse row pointers on
printed pages and outright wrong on handwriting — see the worklog before
trusting them.

## 7. Check the contract test suite

```powershell
uv run python contract/validate.py
```

Runs every fixture: `fixtures/valid/` must pass, `fixtures/invalid/` (one rule
broken each) must be rejected. The same `validate()` function judges fixtures
and live engine output — engines never get a looser referee than the test
suite.

## Where we are / what's next

| Step | Status |
|---|---|
| 1. Contract v1 (`contract/`) | ✅ done |
| 2. Prompt v1 (`prompts/extract_v1.md`) | ✅ done |
| 3. Local 3B engine (`local/run_extract.py`) | ✅ done |
| 4. Mini-benchmark vs `manifest.jsonl` (`eval/benchmark.py`) | ✅ done — 12-page 3B baseline scored |
| 4b. Prompt v2 + `num_ctx` experiment | ✅ done — v2+16k kills the repetition loops (recall 0.82 vs 0.59); format discipline still 7B territory |
| 5. ZeroGPU 7B Space (`space/`) | next |
| 6. Three-engine parity test | planned |

Conventions that bite if you don't know them: **never edit a benchmarked
prompt** (fork to v2); **never let a grammar constrain box ranges** (it mangles
coordinates); **no diagnosis/interpretation fields** can exist in engine output
(enforced at schema level); commit results JSONs but not data or overlay PNGs.
