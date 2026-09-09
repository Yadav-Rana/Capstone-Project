"""ASREngine - speech-to-text behind the voice logging slice.

Bhashini (gov ULCA) remains the intended production path for Indian
languages, but its key approval has stalled (2026-09-09), so the demo path
is LOCAL faster-whisper on CPU: the same Protocol keeps a BhashiniEngine a
drop-in later. The model downloads once into DATA_DIR/models (the
backend-data volume in Docker) and is loaded lazily on first use - startup
stays fast and tests with ASR_ENGINE=stub never touch it.

faster-whisper decodes audio with PyAV (bundled ffmpeg libs), so browser
MediaRecorder formats (webm/opus, ogg) work without a system ffmpeg.
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ..config import get_settings


@dataclass
class ASRResult:
    text: str
    language: str        # detected ISO code, e.g. "hi", "en"
    seconds: float       # audio duration
    model_id: str


class ASREngine(Protocol):
    name: str
    model_id: str

    async def transcribe(self, audio_path: Path) -> ASRResult: ...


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

    async def transcribe(self, audio_path: Path) -> ASRResult:
        model = await self._load()

        def run() -> ASRResult:
            segments, info = model.transcribe(
                str(audio_path), beam_size=5, vad_filter=True)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return ASRResult(text=text, language=info.language,
                             seconds=info.duration, model_id=self.model_id)
        return await asyncio.to_thread(run)


class StubASREngine:
    """No-model engine for tests: the uploaded 'audio' bytes are read as
    UTF-8 and returned as the transcript, so E2E tests exercise the full
    voice endpoint + parser with a plain text file."""
    name = "stub"
    model_id = "stub-asr-v1"

    async def transcribe(self, audio_path: Path) -> ASRResult:
        text = audio_path.read_bytes().decode("utf-8", errors="replace")
        return ASRResult(text=text.strip(), language="en", seconds=0.0,
                         model_id=self.model_id)


def get_asr_engine() -> ASREngine:
    """The engine POST /vitals/voice runs, per ASR_ENGINE."""
    if get_settings().asr_engine == "stub":
        return StubASREngine()
    return WhisperEngine()
