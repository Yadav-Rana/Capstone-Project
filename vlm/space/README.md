---
title: Sehat Sathi VLM 7B
emoji: 🧪
colorFrom: blue
colorTo: green
sdk: gradio
app_file: app.py
pinned: false
license: mit
---

# Sehat Sathi VLM — 7B extraction engine (ZeroGPU)

Thin generation endpoint for the capstone's lab-report extraction module:
Qwen2.5-VL-7B-Instruct behind a single `/extract` API. The caller sends the
page image **and the prompt text** (from the repo's versioned
`vlm/prompts/extract_v*.md`); the Space returns raw model text + timing.
Parsing, box normalization (pixel → contract 0–1000 space) and contract
validation all happen client-side, shared with the local 3B engine, so the
three engines can never drift apart.

This Space is **private** — callers authenticate with an HF token:

```python
from gradio_client import Client, handle_file
client = Client("<user>/<space>", hf_token="hf_...")
r = client.predict(handle_file("page.jpg"), prompt_text, 4096,
                   api_name="/extract")
```

Design, benchmark numbers and the 3B baseline live in the main repo
(`vlm/PLAN.md`, step 5).
