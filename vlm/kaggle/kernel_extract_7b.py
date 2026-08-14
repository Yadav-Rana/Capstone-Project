"""Kaggle GPU kernel: Qwen2.5-VL-7B over the mini-benchmark stride sample.

The 7B engine's generation half (PLAN.md step 5, rerouted from the PRO-gated
HF Space). Deliberately THIN, same rule as the Space design: this kernel only
runs the model and writes raw text + timing per page. The prompts arrive
verbatim in the attached dataset (staged by eval/export_kaggle_input.py from
vlm/prompts/*.md); parsing, box normalization, and contract validation happen
back in the repo (eval/ingest_remote_results.py), shared with the local 3B
engine, so engines can never drift.

Runs as a "script" kernel with GPU + internet (model download) - BOTH require
a phone-verified Kaggle account or the kernel dies at the first network call
(observed 2026-08-14: DNS failure on pip despite enable_internet). The
metadata must pin "machine_shape": "NvidiaTeslaT4" - the default P100 is
sm_60, which Kaggle's preinstalled PyTorch no longer supports (observed
2026-08-15: cudaErrorNoKernelImageForDevice at the first generate). On 2xT4
the model shards fp16 across both GPUs via device_map=auto; greedy decoding,
parity with the local engine's temperature 0. Full 24-generation run: ~80 min.

Outputs in /kaggle/working/:
    <page>.<prompt>.raw.txt    raw model text
    <page>.<prompt>.gen.json   seconds, token counts, model id, prompt version
    RUN_DONE.json              written last - its presence marks a full run
"""

import json
import subprocess
import sys
import time
from pathlib import Path

# Best-effort upgrade: Qwen2.5-VL needs transformers>=4.49. Kaggle's image
# usually ships newer already, so a failed install (no internet before the
# account is phone-verified) is a warning, not a death sentence - the model
# download below is the real internet dependency.
r = subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                    "transformers>=4.49.0", "accelerate"])
if r.returncode:
    print("WARNING: pip install failed - continuing with preinstalled "
          "packages", flush=True)

import torch  # noqa: E402
import transformers  # noqa: E402
from PIL import Image  # noqa: E402
from transformers import (AutoProcessor,  # noqa: E402
                          Qwen2_5_VLForConditionalGeneration)

print(f"transformers {transformers.__version__}", flush=True)

MODEL_ID = "Qwen/Qwen2.5-VL-7B-Instruct"
PROMPT_VERSIONS = ["v2", "v1"]  # v2 first: it is the config being promoted
MAX_NEW_TOKENS = 4096
MIN_PIXELS = 256 * 28 * 28
MAX_PIXELS = 1280 * 28 * 28

# Search recursively: the mount point moved from /kaggle/input/<slug> to
# /kaggle/input/datasets/<owner>/<slug> (observed 2026-08-14), and mounts can
# lag - poll briefly and fail with a directory listing, not StopIteration.
def find_input_dir(wait_s: int = 180) -> Path:
    deadline = time.time() + wait_s
    while True:
        hit = next(Path("/kaggle/input").rglob("pages.json"), None)
        if hit is not None:
            return hit.parent
        if time.time() >= deadline:
            raise RuntimeError(
                "no pages.json anywhere under /kaggle/input; contents: "
                f"{sorted(Path('/kaggle/input').rglob('*'))[:50]}")
        print("input dataset not mounted yet, waiting...", flush=True)
        time.sleep(10)


INPUT_DIR = find_input_dir()
WORK_DIR = Path("/kaggle/working")

print(f"input: {INPUT_DIR}", flush=True)
print(f"cuda devices: {torch.cuda.device_count()}", flush=True)

model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL_ID, torch_dtype=torch.float16, device_map="auto")
processor = AutoProcessor.from_pretrained(
    MODEL_ID, min_pixels=MIN_PIXELS, max_pixels=MAX_PIXELS)

pages = json.loads((INPUT_DIR / "pages.json").read_text(encoding="utf-8"))
prompts = {v: (INPUT_DIR / "prompts" / f"extract_{v}.md").read_text(encoding="utf-8")
           for v in PROMPT_VERSIONS}

for version in PROMPT_VERSIONS:
    for i, page in enumerate(pages, 1):
        stem = Path(page["file"]).stem
        out_raw = WORK_DIR / f"{stem}.{version}.raw.txt"
        if out_raw.exists():  # resumable if the kernel is re-run
            continue
        print(f"[{version} {i}/{len(pages)}] {page['file']} ...", flush=True)
        t0 = time.time()
        messages = [{
            "role": "user",
            "content": [
                {"type": "image"},
                {"type": "text", "text": prompts[version]},
            ],
        }]
        text = processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True)
        with Image.open(INPUT_DIR / "images" / page["file"]) as im:
            image = im.convert("RGB")
        inputs = processor(text=[text], images=[image],
                           padding=True, return_tensors="pt").to(model.device)
        with torch.inference_mode():
            out = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS,
                                 do_sample=False)
        trimmed = out[0][inputs.input_ids.shape[1]:]
        response = processor.decode(trimmed, skip_special_tokens=True)
        seconds = round(time.time() - t0, 1)
        out_raw.write_text(response, encoding="utf-8")
        (WORK_DIR / f"{stem}.{version}.gen.json").write_text(json.dumps({
            "file": page["file"],
            "model": MODEL_ID,
            "prompt": version,
            "seconds": seconds,
            "prompt_tokens": int(inputs.input_ids.shape[1]),
            "completion_tokens": int(trimmed.shape[0]),
            "image_size": [page["width"], page["height"]],
        }, indent=2), encoding="utf-8")
        print(f"    {seconds}s  {int(trimmed.shape[0])} tokens", flush=True)

(WORK_DIR / "RUN_DONE.json").write_text(json.dumps({
    "pages": len(pages), "prompts": PROMPT_VERSIONS}), encoding="utf-8")
print("ALL PAGES DONE", flush=True)
