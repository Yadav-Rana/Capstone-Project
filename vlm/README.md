# VLM Extraction Module — Getting Started

This module is the **open-weight extraction engine** of the project: it turns a
photo/scan of an Indian medical lab report into structured JSON (tests, values,
units, reference ranges, bounding boxes). Everything is built against one
versioned **extraction contract** that every engine — local 3B, cloud 7B,
Gemini — must satisfy, so the backend never depends on a specific model.

Design and rationale live in [`PLAN.md`](PLAN.md); the dated process record is
[`../logs/worklog.md`](../logs/worklog.md). This README is just the "make it
run on a fresh machine" path, current as of step 3 (local 3B rig working).

## Layout

```
vlm/
  contract/    schema.json (the contract, JSON Schema 2020-12) + validate.py
               + fixtures/ (hand-labeled valid pages, rule-breaking invalid ones)
  prompts/     extract_v1.md — sent verbatim by every engine; frozen once
               benchmarked (changes fork to v2, see prompts/README.md)
  local/       run_extract.py — runner for the local Ollama engine
  eval/        extract_lab_reports.py (build the benchmark set)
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
```

Modes: `plain` (parse whatever comes back), `json` (Ollama JSON grammar),
`schema` (contract schema as the grammar — **fixes all structural errors**, use
it; remaining failures are semantic). Outputs land in `eval/results/local-3b/`
as `<page>.<mode>.json` / `.raw.txt` / `.meta.json`; every result is validated
against the contract (`contract/validate.py`) and the verdict printed.

Expectations calibrated on real pages (worklog 2026-08-04): printed text
transcribes with zero digit errors; handwritten pages fail almost totally at 3B
(that's 7B/Gemini territory); `num_ctx` is already set to 8192 because the
default 4k overflows with an image attached.

## 5. Eyeball the boxes

Models return boxes in whatever space they like (3B: **pixel coords**, not the
contract's normalized 0–1000 — adapters normalize, never the model). To audit
them, draw them on the page:

```powershell
uv run python eval/overlay_boxes.py eval/results/local-3b/test_00003.schema.json
```

Writes `<page>.<mode>.boxes.png` next to the result. Green = box as returned;
red = clamped or degenerate (scrambled coordinates made visible instead of
silently cropped). 3B boxes are coarse row pointers on printed pages and
outright wrong on handwriting — see the worklog before trusting them.

## 6. Check the contract test suite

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
| 4. Mini-benchmark vs `manifest.jsonl` | next |
| 5. ZeroGPU 7B Space (`space/`) | planned |
| 6. Three-engine parity test | planned |

Conventions that bite if you don't know them: **never edit a benchmarked
prompt** (fork to v2); **never let a grammar constrain box ranges** (it mangles
coordinates); **no diagnosis/interpretation fields** can exist in engine output
(enforced at schema level); commit results JSONs but not data or overlay PNGs.
