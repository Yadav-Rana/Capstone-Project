"""Vitals logging - manual entry and the voice slice.

Voice follows the same verify-before-commit stance as extraction:
POST /vitals/voice only transcribes and proposes candidates; nothing lands
in vitals_logs until the user confirms each one through POST /vitals. The
audio file is kept under DATA_DIR/audio as evidence, like page images.
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import consent, plausibility
from ..asr.engine import ASRUnavailable, get_asr_engine
from ..asr.parse import parse_vitals
from ..auth import current_user_id
from ..config import get_settings
from ..db import get_read_session, get_session
from ..models import VitalLog
from ..schemas import (CheckOut, VitalIn, VitalOut, VoiceCandidate,
                       VoiceParseOut)

router = APIRouter(prefix="/vitals", tags=["vitals"])

AUDIO_MIME_SUFFIX = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "text/plain": ".txt",  # ASR_ENGINE=stub test path
}
MAX_AUDIO_BYTES = 15 * 1024 * 1024  # ~90s of webm/opus with headroom


@router.get("", response_model=list[VitalOut])
async def list_vitals(
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> list[VitalLog]:
    result = await session.scalars(
        select(VitalLog).where(VitalLog.user_id == user_id)
        .order_by(VitalLog.measured_at.desc()).limit(100))
    return list(result)


@router.post("", response_model=VitalOut, status_code=201)
async def log_vital(
    body: VitalIn,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> VitalLog:
    if body.kind == "bp" and body.value2 is None:
        raise HTTPException(422, "bp needs value (systolic) and value2 "
                                 "(diastolic)")
    if body.kind == "bp" and body.value2 is not None \
            and body.value <= body.value2:
        raise HTTPException(422, "systolic must exceed diastolic")
    check = plausibility.check_vital(body.kind, body.value, body.value2,
                                     body.unit)
    if check is not None:
        # no paper behind a logged vital: a value that cannot be real is a
        # slip of the tongue or the keyboard, never saved
        raise HTTPException(422, {
            "code": "implausible",
            "message": "this reading cannot be real - say or type it again",
            "check": check.as_dict()})
    vital = VitalLog(user_id=user_id, kind=body.kind, value=body.value,
                     value2=body.value2, unit=body.unit, source=body.source,
                     note=body.note)
    if body.measured_at is not None:
        vital.measured_at = body.measured_at
    session.add(vital)
    await session.commit()
    await session.refresh(vital)
    return vital


@router.post("/voice", response_model=VoiceParseOut)
async def voice_to_candidates(
    file: UploadFile,
    # the speaker's language picks the Bhashini model; omitted = ASR_LANGUAGE
    language: Literal["hi", "en", "pa"] | None = Form(None),
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> VoiceParseOut:
    # browsers send parameters ("audio/webm;codecs=opus") - match the bare type
    mime = (file.content_type or "").split(";")[0].strip().lower()
    suffix = AUDIO_MIME_SUFFIX.get(mime)
    if suffix is None:
        raise HTTPException(415, f"unsupported type {file.content_type!r}; "
                                 f"allowed: {sorted(AUDIO_MIME_SUFFIX)}")
    data = await file.read()
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "audio exceeds 15 MB - keep clips short")
    if not data:
        raise HTTPException(422, "empty file")

    audio_dir = get_settings().data_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    path = audio_dir / f"{uuid.uuid4()}{suffix}"
    path.write_bytes(data)

    # the clip leaves the server (Bhashini) only with consent (app/consent.py);
    # otherwise the local Whisper model transcribes it - slower, never sent
    engine = get_asr_engine(
        external=await consent.has_consent(session, user_id))
    try:
        result = await engine.transcribe(path, language)
    except ASRUnavailable as exc:  # service down and no fallback left
        raise HTTPException(503, f"voice service unavailable: {exc}") from exc
    except Exception as exc:  # bad/truncated audio must not 500 opaquely
        raise HTTPException(422, f"could not transcribe: {exc}") from exc

    candidates = parse_vitals(result.text)
    return VoiceParseOut(
        transcript=result.text, language=result.language,
        engine=result.engine, model_id=result.model_id,
        candidates=[VoiceCandidate(kind=c.kind, value=c.value,
                                   value2=c.value2, unit=c.unit,
                                   matched=c.matched, check=_check_out(c))
                    for c in candidates])


def _check_out(c) -> CheckOut | None:
    check = plausibility.check_vital(c.kind, c.value, c.value2, c.unit)
    return CheckOut(**check.as_dict()) if check else None
