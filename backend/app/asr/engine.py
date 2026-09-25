"""ASREngine - speech-to-text behind the voice logging slice.

Bhashini (the government ULCA pipeline; keys from the "Udyat" portal,
2026-09-14) is the primary engine: AI4Bharat models hosted on Dhruva, one
per language, with inverse text normalisation so "एक सौ चालीस" arrives as
"140" - the form the vitals parser reads. Two credentials, two calls:
the Udyat/ULCA key only looks up which model serves a language (config
call, cached), the inference key authorises the transcription itself.

Local faster-whisper (CPU) stays as the fallback (ASR_FALLBACK): when
Bhashini is unreachable or rejects the keys, the same clip is transcribed
locally instead of failing the user. The Whisper model downloads once into
DATA_DIR/models (the backend-data volume in Docker) and loads lazily - it
costs nothing until the first fallback. Tests use ASR_ENGINE=stub.
"""

import asyncio
import base64
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

from ..config import get_settings
from .audio import SAMPLE_RATE, to_wav16k

log = logging.getLogger(__name__)

ASR_LANGUAGES = ("hi", "en", "pa")


@dataclass
class ASRResult:
    text: str
    language: str        # ISO code, e.g. "hi", "en"
    seconds: float       # audio duration
    model_id: str
    engine: str          # the engine that actually produced the text


class ASRUnavailable(RuntimeError):
    """The service could not be used (keys, network, 5xx) - the audio may be
    fine, so a fallback engine is worth trying. Undecodable audio is NOT
    this: it would fail on every engine."""


class ASREngine(Protocol):
    name: str
    model_id: str

    async def transcribe(self, audio_path: Path,
                         language: str | None = None) -> ASRResult: ...


class BhashiniEngine:
    """Bhashini ULCA pipeline (MeitY) - hosted, free PoC tier."""
    name = "bhashini"
    model_id = "bhashini"

    # used when the config call fails; these are what it returned on
    # 2026-09-14 for the MeitY pipeline
    DEFAULT_SERVICE_IDS = {
        "hi": "ai4bharat/conformer-hi-gpu--t4",
        "en": "ai4bharat/whisper-medium-en--gpu--t4",
        "pa": "ai4bharat/conformer-multilingual-indo_aryan-gpu--t4",
    }
    CONFIG_TTL_S = 24 * 3600
    CONFIG_RETRY_S = 300

    _service_ids: dict[str, str] = {}
    _next_fetch: float | None = None     # monotonic deadline; None = never fetched
    _lock = asyncio.Lock()

    async def _service_id(self, client: httpx.AsyncClient, language: str) -> str:
        cls = type(self)
        s = get_settings()
        due = cls._next_fetch is None or time.monotonic() >= cls._next_fetch
        if s.bhashini_udyat_key and due:
            async with cls._lock:
                if cls._next_fetch is None or time.monotonic() >= cls._next_fetch:
                    try:
                        cls._service_ids = await self._fetch_service_ids(client)
                        cls._next_fetch = time.monotonic() + cls.CONFIG_TTL_S
                    except (httpx.HTTPError, KeyError, IndexError, TypeError,
                            ValueError) as exc:
                        log.warning("bhashini config call failed (%s) - using "
                                    "built-in service ids", type(exc).__name__)
                        cls._next_fetch = time.monotonic() + cls.CONFIG_RETRY_S
        service_id = (cls._service_ids.get(language)
                      or self.DEFAULT_SERVICE_IDS.get(language))
        if service_id is None:
            raise ValueError(f"no Bhashini speech model for language {language!r}")
        return service_id

    async def _fetch_service_ids(self, client: httpx.AsyncClient) -> dict[str, str]:
        s = get_settings()
        r = await client.post(
            s.bhashini_config_url,
            json={"pipelineTasks": [{"taskType": "asr"}],
                  "pipelineRequestConfig": {"pipelineId": s.bhashini_pipeline_id}},
            headers={"ulcaApiKey": s.bhashini_udyat_key})
        r.raise_for_status()
        ids: dict[str, str] = {}
        for cfg in r.json()["pipelineResponseConfig"][0]["config"]:
            ids.setdefault(cfg["language"]["sourceLanguage"], cfg["serviceId"])
        return ids

    async def transcribe(self, audio_path: Path,
                         language: str | None = None) -> ASRResult:
        s = get_settings()
        lang = language or s.asr_language
        if not s.bhashini_inference_key:
            raise ASRUnavailable("no Bhashini inference key configured")
        wav, seconds = await asyncio.to_thread(to_wav16k, audio_path)

        async with httpx.AsyncClient(timeout=s.bhashini_timeout_s) as client:
            service_id = await self._service_id(client, lang)
            body = {
                "pipelineTasks": [{"taskType": "asr", "config": {
                    "language": {"sourceLanguage": lang},
                    "serviceId": service_id,
                    "audioFormat": "wav",
                    "samplingRate": SAMPLE_RATE,
                    "preProcessors": ["vad"],
                    "postProcessors": ["itn"],   # spoken numbers -> digits
                }}],
                "inputData": {"audio": [
                    {"audioContent": base64.b64encode(wav).decode()}]},
            }
            try:
                r = await client.post(
                    s.bhashini_compute_url, json=body,
                    headers={"Authorization": s.bhashini_inference_key})
            except httpx.HTTPError as exc:
                raise ASRUnavailable(
                    f"Bhashini unreachable ({type(exc).__name__})") from exc
        if r.status_code in (401, 403):
            raise ASRUnavailable("Bhashini rejected the inference key")
        if r.status_code != 200:
            raise ASRUnavailable(f"Bhashini returned {r.status_code}: "
                                 f"{r.text[:200]}")
        try:
            text = r.json()["pipelineResponse"][0]["output"][0]["source"] or ""
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ASRUnavailable("unexpected Bhashini response shape") from exc
        return ASRResult(text=text.strip(), language=lang, seconds=seconds,
                         model_id=service_id, engine=self.name)


class WhisperEngine:
    """Local faster-whisper (CTranslate2, int8) - free, offline, CPU-only.
    The model object is process-global: loading takes seconds and ~0.5 GB,
    so it happens once, guarded by a lock against concurrent first calls."""
    name = "whisper"

    _model = None
    _lock = asyncio.Lock()

    def __init__(self) -> None:
        s = get_settings()
        self.model_id = f"faster-whisper-{s.whisper_model}-{s.whisper_compute}"

    async def _load(self):
        cls = type(self)
        if cls._model is None:
            async with cls._lock:
                if cls._model is None:
                    s = get_settings()
                    root = s.data_dir / "models" / "whisper"
                    root.mkdir(parents=True, exist_ok=True)

                    # a pre-downloaded model dir wins over the Hub: some
                    # networks reset Python TLS to huggingface.co (curl is
                    # fine - the db_prefer_ipv4 story again), so the model
                    # can be fetched out-of-band into
                    # DATA_DIR/models/whisper/faster-whisper-<name>/
                    local = root / f"faster-whisper-{s.whisper_model}"
                    ref = (str(local) if (local / "model.bin").is_file()
                           else s.whisper_model)

                    def load():
                        from faster_whisper import WhisperModel
                        return WhisperModel(
                            ref, device="cpu",
                            compute_type=s.whisper_compute,
                            download_root=str(root))
                    cls._model = await asyncio.to_thread(load)
        return cls._model

    async def transcribe(self, audio_path: Path,
                         language: str | None = None) -> ASRResult:
        model = await self._load()

        def run() -> ASRResult:
            segments, info = model.transcribe(
                str(audio_path), beam_size=5, vad_filter=True,
                language=language)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return ASRResult(text=text, language=info.language,
                             seconds=info.duration, model_id=self.model_id,
                             engine=self.name)
        return await asyncio.to_thread(run)


class FallbackASREngine:
    """Primary engine, then the fallback - but only when the primary is
    unavailable (ASRUnavailable), never for audio that cannot be decoded."""

    def __init__(self, primary: ASREngine, fallback: ASREngine) -> None:
        self.primary, self.fallback = primary, fallback
        self.name = f"{primary.name}+{fallback.name}"
        self.model_id = primary.model_id

    async def transcribe(self, audio_path: Path,
                         language: str | None = None) -> ASRResult:
        try:
            return await self.primary.transcribe(audio_path, language)
        except ASRUnavailable as exc:
            log.warning("%s unavailable (%s) - falling back to %s",
                        self.primary.name, exc, self.fallback.name)
            return await self.fallback.transcribe(audio_path, language)


class StubASREngine:
    """No-model engine for tests: the uploaded 'audio' bytes are read as
    UTF-8 and returned as the transcript, so E2E tests exercise the full
    voice endpoint + parser with a plain text file."""
    name = "stub"
    model_id = "stub-asr-v1"

    async def transcribe(self, audio_path: Path,
                         language: str | None = None) -> ASRResult:
        text = audio_path.read_bytes().decode("utf-8", errors="replace")
        return ASRResult(text=text.strip(), language=language or "en",
                         seconds=0.0, model_id=self.model_id,
                         engine=self.name)


def get_asr_engine(external: bool = True) -> ASREngine:
    """The engine POST /vitals/voice runs, per ASR_ENGINE / ASR_FALLBACK.
    `external=False` (no consent to send the clip anywhere, app/consent.py)
    forces the local Whisper model whatever ASR_ENGINE says - the stub is
    local too, so tests keep it."""
    s = get_settings()
    if s.asr_engine == "stub":
        return StubASREngine()
    if s.asr_engine == "whisper" or not external:
        return WhisperEngine()
    if s.asr_fallback:
        return FallbackASREngine(BhashiniEngine(), WhisperEngine())
    return BhashiniEngine()
