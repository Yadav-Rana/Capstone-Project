# Prompts

One prompt per version, shared verbatim by every engine (Gemini / local 3B /
ZeroGPU 7B) — engine parity is only meaningful if the prompt is identical.
The file content IS the prompt: adapters send it as-is, no templating.

- `extract_v1.md` — targets contract v1 (`contract/schema.json`). Two-pass
  (count, then extract), box-mandatory, transcribe-never-normalize.

Rules:
- Never edit a shipped version in place once benchmark numbers exist against
  it — copy to `extract_v2.md` and change that. (Same discipline as Alembic
  migrations: applied versions are frozen.)
- Prompt changes and contract changes travel together: if the contract bumps,
  the prompt that targets it bumps too.
- Structured-output enforcement (Gemini `response_schema`, Ollama
  `format: json`) is belt-and-braces ON TOP of the prompt, never instead of it —
  the weakest engine must still be steered by words alone.
