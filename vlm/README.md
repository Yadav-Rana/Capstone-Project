# VLM Extraction Module — Getting Started

This module is the **open-weight extraction engine** of the project: it turns a
photo/scan of an Indian medical lab report into structured JSON (tests, values,
units, reference ranges, bounding boxes). Everything is built against one
versioned **extraction contract** that every engine — local 3B, cloud 7B,
Gemini — must satisfy, so the backend never depends on a specific model.

Design and rationale live in [`PLAN.md`](PLAN.md); the dated process record is
[`../logs/worklog.md`](../logs/worklog.md). This README is just the "make it
run on a fresh machine" path, current as of step 6 (three engines benchmarked).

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
  kaggle/      (step 5) 7B engine as a Kaggle GPU kernel — kernel script +
               metadata; inputs staged by eval/export_kaggle_input.py, results
               ingested by eval/ingest_remote_results.py
  gemini/      (step 6) Gemini engine — run_bench.py calls the API directly
               over the same stride sample; needs a free API key (see §5c)
  space/       ZeroGPU Gradio app for the 7B engine — kept for a future HF PRO
               account (Gradio Spaces went PRO-only 2026-08-14); Kaggle is the
               active 7B path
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
- **7B v2, all 12 pages (2026-08-15, Kaggle T4×2):** `mined_pair_recall
  0.944`, `value_grounded_rate 0.985`, `gt_decimal_coverage 0.996`,
  `value_unit_leak_rate 0.059` (vs 0.487 at 3B — the format-discipline
  hypothesis confirmed), 12/12 parse, 10/12 contract-valid. 7B v1 on the same
  pages: grounded 0.834 with v1's empty-value transcription pathology still
  present (one page emits 35 items, only 16 grounded) — the v2 prompt matters
  at 7B too. See §5b for how to reproduce.
- **Gemini 3.7 Flash v2, all 12 pages (2026-08-15):** `mined_pair_recall
  0.992`, `value_grounded_rate 1.00`, `gt_decimal_coverage 0.984`, unit/flag
  leaks 0.0, **12/12 contract-valid** — essentially a solved benchmark on
  printed pages, at 3–13 s/page. v1 control (first 3 pages, rest
  quota-blocked): identical perfection — Gemini is prompt-insensitive where
  the Qwen engines are not. See §5c.

### 5b. The 7B engine (Kaggle GPU kernel)

HF Gradio Spaces went PRO-only, so the 7B runs as a Kaggle script kernel
(needs a **phone-verified** Kaggle account — without it kernels get no
internet and die at the model download):

```powershell
uv run python eval/export_kaggle_input.py     # stage the same stride sample
uv run --with kaggle kaggle datasets create -p "<abs path>\eval\data\kaggle-7b-input"
uv run --with kaggle kaggle kernels push -p "<abs path>\kaggle"   # runs ~80 min
uv run --with kaggle kaggle kernels output yadavrana/sehat-sathi-7b-extract -p <dir>
uv run python eval/ingest_remote_results.py --src <dir> --prompt v2 --out bench-7b-v2
uv run python eval/score_benchmark.py --dir eval/results/bench-7b-v2
```

Kaggle CLI paths must be **absolute** on Windows (relative `-p` hits a
path-join bug), and the kernel must pin `"machine_shape": "NvidiaTeslaT4"` —
the default P100 (sm_60) is no longer supported by Kaggle's preinstalled
PyTorch. The kernel only generates (raw text + timing); parsing, box
normalization, and validation replay locally through the same shared code as
the 3B engine.

### 5c. The Gemini engine (step 6 — direct API)

Needs a free API key from <https://aistudio.google.com/apikey>. The runner
looks for it in `GEMINI_API_KEY`, then a `GEMINI_API_KEY=` line in `vlm/.env`
(gitignored — never commit it), then `~/.gemini/api_key`:

```powershell
uv run python gemini/run_bench.py --box-space norm1000              # v2, 12 pages
uv run python gemini/run_bench.py --box-space norm1000 --prompt v1  # v1 control
uv run python eval/score_benchmark.py --dir eval/results/bench-gemini-v2
```

Gotchas that cost a run each (2026-08-15):

- **`gemini-2.5-flash` 404s for new accounts** ("no longer available to new
  users") even though ListModels still shows it — the default is pinned to
  `gemini-3.7-flash` (a fixed version, not `gemini-flash-latest`, so the
  benchmark stays reproducible).
- **The free tier is 20 requests/day per model** (measured from the 429 body;
  the docs no longer publish numbers). One 12-page sweep plus retries burns a
  day's budget for that model — plan a bench day per prompt version, or spread
  across Flash variants. Resets midnight Pacific.
- `--thinking-budget 0` is requested for parity with the greedy Qwen engines,
  but 3.7 keeps a small thinking floor anyway (~60 tokens, recorded per page
  in meta as `thoughts_tokens`).

The runner is resumable exactly like the others: rate-limited pages get no
meta file and are picked up by re-running the same command. `--model` with
`--tag` writes another model's run to its own folder
(`bench-gemini-v2-<tag>`), leaving the pinned model's results alone.

**Choosing the backup model (2026-09-27)** - the app's second engine when
3.7 is down or out of quota (backend `EXTRACT_FALLBACK_MODEL`). Same 12
pages, prompt v2, norm1000, same scorer:

| model | pages | contract-valid | pair recall | pair grounded | name grounded | median s/page |
|---|---|---|---|---|---|---|
| gemini-3.7-flash (main) | 12 | 12 | 0.992 | 0.985 | 0.986 | 7.2 |
| **gemini-3.5-flash** (backup) | 11 | 11 | 0.992 | 1.000 | 1.000 | 32.2 |
| gemini-3.8-flash | 6 | 6 | 0.982 | 0.966 | 0.969 | 24.5 |

3.8 hit 429 after 6 pages (a smaller free allowance - a poor backup); 3.5
matches 3.7 on every metric, 4x slower. One page of 3.5 was not scored (rate
limited on the last call). A live call through the backend engine returned
a reversed box on one item, which the contract rejects exactly as it would
for 3.7 - the backup raises the odds of a read, it does not bypass the
referee.

## 6. Eyeball the boxes

Models return boxes in whatever space they like — the adapter normalizes them
into the contract's 0–1000 space, never the model. Confirmed per engine by
overlay: the 3B (Ollama) emits **original-image pixel coords**; the 7B
(transformers) emits pixel coords in the **processor-resized image** (Qwen's
native grounding space — `ingest_remote_results.py` replicates the
`smart_resize` math to recover the right divisor; normalizing against the
original dims squashes every box toward the top-left); Gemini emits
**`[x0,y0,x1,y1]` order at 0–1000 scale** — the prompt's axis order but its
own native normalized scale (`gemini/run_bench.py --box-space norm1000`;
the adapter's `suspect_normalized` audit is what caught it). Three engines,
three conventions — the per-engine overlay check is not optional. Gemini's
boxes are also the tightest of the three: exact row spans, vs coarse row
pointers from both Qwen engines. Stored result JSONs
are therefore contract-space; to audit them, draw them on the page:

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
| 5. 7B engine (`kaggle/`, rerouted from the PRO-gated `space/`) | ✅ done — 12-page bench: recall 0.944, grounded 0.985, unit leak 0.059 |
| 6. Three-engine parity test (`gemini/`) | ✅ done — Gemini v2: recall 0.992, grounded 1.00, 12/12 valid; v1 control finishes after the daily quota reset |

Conventions that bite if you don't know them: **never edit a benchmarked
prompt** (fork to v2); **never let a grammar constrain box ranges** (it mangles
coordinates); **no diagnosis/interpretation fields** can exist in engine output
(enforced at schema level); commit results JSONs but not data or overlay PNGs.
