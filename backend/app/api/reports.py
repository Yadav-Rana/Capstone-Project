"""Report upload + status endpoints.

Auth note: Neon Auth JWT verification is a later slice - until then the
caller identifies via the X-User-Id header (defaults to "dev-user"). The
endpoint shapes won't change when real auth replaces the header, only where
user_id comes from.
"""

import hashlib
import uuid

from fastapi import (APIRouter, BackgroundTasks, Depends, Header,
                     HTTPException, Response, UploadFile)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db import get_session
from ..ingest import ingest_report
from ..models import Report
from ..schemas import ReportDetail, ReportOut
from ..storage import save_upload

router = APIRouter(prefix="/reports", tags=["reports"])

ALLOWED_MIME = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


@router.post("", response_model=ReportOut, status_code=201)
async def upload_report(
    file: UploadFile,
    background: BackgroundTasks,
    response: Response,
    session: AsyncSession = Depends(get_session),
    user_id: str = Header("dev-user", alias="X-User-Id"),
) -> Report:
    if file.content_type not in ALLOWED_MIME:
        raise HTTPException(415, f"unsupported type {file.content_type!r}; "
                                 f"allowed: {sorted(ALLOWED_MIME)}")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "file exceeds 25 MB")
    if not data:
        raise HTTPException(422, "empty file")

    sha256 = hashlib.sha256(data).hexdigest()

    # cache-by-hash: same user + same bytes = the existing report, no rework
    existing = await session.scalar(
        select(Report).where(Report.user_id == user_id,
                             Report.sha256 == sha256))
    if existing is not None:
        response.status_code = 200
        return existing

    suffix = ALLOWED_MIME[file.content_type]
    upload_path = save_upload(sha256, suffix, data)
    report = Report(
        user_id=user_id,
        filename=file.filename or f"upload{suffix}",
        mime_type=file.content_type,
        byte_size=len(data),
        sha256=sha256,
    )
    session.add(report)
    await session.commit()
    await session.refresh(report)

    background.add_task(ingest_report, report.id, upload_path,
                        file.content_type)
    return report


@router.get("", response_model=list[ReportOut])
async def list_reports(
    session: AsyncSession = Depends(get_session),
    user_id: str = Header("dev-user", alias="X-User-Id"),
) -> list[Report]:
    result = await session.scalars(
        select(Report).where(Report.user_id == user_id)
        .order_by(Report.created_at.desc()))
    return list(result)


@router.get("/{report_id}", response_model=ReportDetail)
async def get_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user_id: str = Header("dev-user", alias="X-User-Id"),
) -> Report:
    report = await session.scalar(
        select(Report)
        .where(Report.id == report_id, Report.user_id == user_id)
        .options(selectinload(Report.pages)))
    if report is None:
        raise HTTPException(404, "report not found")
    report.pages.sort(key=lambda p: p.page_index)
    return report
