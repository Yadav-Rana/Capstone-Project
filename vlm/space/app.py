"""ZeroGPU Space: Qwen2.5-VL-7B extraction endpoint (PLAN.md step 5).

Deliberately THIN: this app only runs the model and returns raw generated
text plus timing/token counts. Everything that defines the extraction -
prompt text, JSON parsing, box normalization, contract validation - lives in
the caller (eval/benchmark.py --engine space, later the backend SpaceEngine),
which sends the prompt verbatim from vlm/prompts/*.md with every request.
That keeps prompt/contract parity with the local 3B engine by construction:
nothing inside the Space can drift from the repo.

API (drive with gradio_client, HF token required - the Space is private):
    client.predict(image, prompt_text, max_new_tokens, api_name="/extract")
    -> JSON dict: {text, seconds, prompt_tokens, completion_tokens, model}

ZeroGPU notes: the model loads once at startup; each /extract call runs
inside @spaces.GPU (quota: GPU-seconds/day; first call after idle pays a
cold start). No grammar-constrained decoding here (that is an Ollama
feature) - step 5 first measures 7B's native JSON discipline; constrained
decoding (outlines / lm-format-enforcer) is the fallback if structure fails.
"""

import time

import gradio as gr
import spaces
import torch
from qwen_vl_utils import process_vision_info
from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

MODEL_ID = "Qwen/Qwen2.5-VL-7B-Instruct"

# 256-1280 visual tokens per image: enough for dense lab-report tables
# without blowing the context or the GPU-seconds quota.
MIN_PIXELS = 256 * 28 * 28
MAX_PIXELS = 1280 * 28 * 28

model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    MODEL_ID, torch_dtype=torch.bfloat16)
model.to("cuda")  # ZeroGPU intercepts this; the device is attached per-call
processor = AutoProcessor.from_pretrained(
    MODEL_ID, min_pixels=MIN_PIXELS, max_pixels=MAX_PIXELS)


@spaces.GPU(duration=120)
def extract(image_path: str, prompt: str, max_new_tokens: float = 4096) -> dict:
    """One page -> raw model text. Greedy decoding (parity with the local
    engine's temperature 0); the caller parses and validates."""
    if not image_path:
        raise gr.Error("no image supplied")
    if not (prompt or "").strip():
        raise gr.Error("no prompt supplied - the caller must send the "
                       "versioned prompt text (vlm/prompts/extract_v*.md)")
    t0 = time.time()
    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": image_path},
            {"type": "text", "text": prompt},
        ],
    }]
    text = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True)
    image_inputs, video_inputs = process_vision_info(messages)
    inputs = processor(text=[text], images=image_inputs, videos=video_inputs,
                       padding=True, return_tensors="pt").to("cuda")
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=int(max_new_tokens),
                             do_sample=False)
    trimmed = out[0][inputs.input_ids.shape[1]:]
    response = processor.decode(trimmed, skip_special_tokens=True)
    return {
        "text": response,
        "seconds": round(time.time() - t0, 1),
        "prompt_tokens": int(inputs.input_ids.shape[1]),
        "completion_tokens": int(trimmed.shape[0]),
        "model": MODEL_ID,
    }


demo = gr.Interface(
    fn=extract,
    inputs=[
        gr.Image(type="filepath", label="report page"),
        gr.Textbox(lines=4, label="prompt (sent verbatim by the caller)"),
        gr.Number(value=4096, label="max_new_tokens"),
    ],
    outputs=gr.JSON(label="raw generation + meta"),
    title="Sehat Sathi VLM - Qwen2.5-VL-7B extraction engine",
    description="Thin generation endpoint: prompt in, raw text out. "
                "Parsing, box normalization and contract validation happen "
                "in the caller (see the repo's vlm/ module).",
    flagging_mode="never",
)

if __name__ == "__main__":
    demo.launch(show_api=True)
