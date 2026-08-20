"""Extraction engines behind one interface.

An engine takes one page image and returns EngineResult: the raw model text
(evidence), the parsed doc with boxes already normalized to contract space
(each engine owns its confirmed box convention - vlm/README.md section 6),
and the box audit. Validation is NOT the engine's job: the orchestrator
(app/extract.py) judges every engine with the same contract.validate().

Engines declare provider/model/daily_limit so the orchestrator can enforce
quota_ledger before spending a request.

GeminiEngine ports vlm/gemini/run_bench.py (step-6 parity runner, 12/12
contract-valid): same endpoint, same generationConfig, same thought-part-safe
parsing. Box convention: prompt order [x0,y0,x1,y1] at Gemini's native 0-1000
scale (norm1000) - confirmed by overlay on 2026-08-15.
"""

import asyncio
import base64
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx

from ..config import get_settings
from .contract import normalize_boxes

PROMPTS_DIR = Path(__file__).parent / "prompts"
GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
              "{model}:generateContent")


class QuotaExhaustedError(Exception):
    """The provider says the daily quota is spent (429 with a PerDay quota
    id). Not a failure of the page - it stays pending for a later run."""


@dataclass
class EngineResult:
    raw: str                      # raw model text - the pre-adapter evidence
    parsed: dict | None           # boxes already in contract space
    parse_error: str | None
    box_audit: dict | None
    seconds: float
    meta: dict = field(default_factory=dict)  # tokens, finish_reason, ...


class Engine(Protocol):
    name: str            # extractions.engine value, e.g. "gemini"
    provider: str        # quota_ledger.provider
    model_id: str        # e.g. "gemini-3.7-flash"
    prompt_version: str  # e.g. "v2"
    daily_limit: int     # requests/day for quota_ledger enforcement

    async def extract(self, image_bytes: bytes, mime_type: str,
                      width: int, height: int) -> EngineResult: ...


def _load_prompt(version: str) -> str:
    return (PROMPTS_DIR / f"extract_{version}.md").read_text(encoding="utf-8")


def gemini_api_key() -> str:
    """Env / root .env via settings, then ~/.gemini/api_key - the same order
    as the vlm runner, so one key setup serves both."""
    key = get_settings().gemini_api_key.strip()
    if not key:
        key_file = Path.home() / ".gemini" / "api_key"
        if key_file.exists():
            key = key_file.read_text(encoding="utf-8").strip()
    if not key:
        raise RuntimeError("no Gemini API key: set GEMINI_API_KEY in the root "
                           ".env or write it to ~/.gemini/api_key")
    return key


class GeminiEngine:
    name = "gemini"
    provider = "gemini"
    prompt_version = "v2"

    def __init__(self) -> None:
        settings = get_settings()
        self.model_id = settings.gemini_model
        self.daily_limit = settings.gemini_daily_limit
        self._prompt = _load_prompt(self.prompt_version)

    async def _post(self, client: httpx.AsyncClient, payload: dict,
                    attempts: int = 3) -> httpx.Response:
        """5xx and per-minute 429s retry with backoff; a per-DAY 429 raises
        QuotaExhaustedError immediately - at 20 RPD, waiting won't help."""
        for attempt in range(1, attempts + 1):
            resp = await client.post(
                GEMINI_URL.format(model=self.model_id),
                params={"key": gemini_api_key()},
                json=payload, timeout=300)
            if resp.status_code == 429 and "PerDay" in resp.text:
                raise QuotaExhaustedError(
                    f"gemini daily quota exhausted for {self.model_id}")
            if (resp.status_code == 429 or resp.status_code >= 500) \
                    and attempt < attempts:
                wait = min(int(resp.headers.get("Retry-After", 0)) or 15, 60)
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError("unreachable")  # loop always returns or raises

    async def extract(self, image_bytes: bytes, mime_type: str,
                      width: int, height: int) -> EngineResult:
        payload = {
            "contents": [{"parts": [
                {"inline_data": {"mime_type": mime_type,
                                 "data": base64.b64encode(image_bytes).decode()}},
                {"text": self._prompt},
            ]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "maxOutputTokens": 8192,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        t0 = time.time()
        async with httpx.AsyncClient() as client:
            resp = await self._post(client, payload)
        seconds = time.time() - t0
        body = resp.json()
        # Thinking models may interleave thought parts - keep answer text only.
        try:
            parts = body["candidates"][0]["content"]["parts"]
            raw = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        except (KeyError, IndexError):
            raw = ""
        usage = body.get("usageMetadata", {})

        parsed, parse_error, audit = None, None, None
        try:
            doc = json.loads(raw)
        except json.JSONDecodeError as e:
            parse_error = str(e)
        else:
            if isinstance(doc, dict):
                # Confirmed convention: [x0,y0,x1,y1] already 0-1000.
                audit = normalize_boxes(doc, 1000, 1000)
                parsed = doc
            else:
                parse_error = f"expected a JSON object, got {type(doc).__name__}"
        return EngineResult(
            raw=raw, parsed=parsed, parse_error=parse_error, box_audit=audit,
            seconds=round(seconds, 1),
            meta={
                "eval_count": usage.get("candidatesTokenCount"),
                "thoughts_tokens": usage.get("thoughtsTokenCount"),
                "finish_reason": (body.get("candidates") or [{}])[0].get("finishReason"),
            },
        )
