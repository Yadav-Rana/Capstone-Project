"""Browser audio -> 16 kHz mono 16-bit PCM WAV, the format Bhashini's ASR
models are served at. PyAV (bundled ffmpeg libs, also what faster-whisper
decodes with) reads MediaRecorder's webm/opus and ogg as well as
wav/mp3/m4a, so no system ffmpeg is needed.
"""

import io
import wave
from pathlib import Path

import av

SAMPLE_RATE = 16_000


def to_wav16k(path: Path) -> tuple[bytes, float]:
    """(wav bytes, duration seconds). Raises on files that are not audio -
    those fail on every engine, so they are not a reason to fall back."""
    pcm = bytearray()
    with av.open(str(path)) as container:
        if not container.streams.audio:
            raise ValueError("the upload has no audio track")
        resampler = av.AudioResampler(format="s16", layout="mono",
                                      rate=SAMPLE_RATE)
        frames = [*container.decode(audio=0), None]  # None flushes
        for frame in frames:
            for out in resampler.resample(frame):
                # packed s16 mono: 2 bytes/sample; the plane may be padded
                pcm += bytes(out.planes[0])[: out.samples * 2]
    if not pcm:
        raise ValueError("the recording contained no audio")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(pcm))
    return buf.getvalue(), len(pcm) / 2 / SAMPLE_RATE
