"""Report upload + status endpoints.

Every endpoint is scoped to the caller: user_id comes from the verified
Neon Auth bearer token (app/auth.py) and every query filters on it, so a
foreign report id is a 404, never a leak.
"""

import hashlib
import uuid

from fastapi import (APIRouter, BackgroundTasks, Depends, HTTPException,
                     Response, UploadFile)
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import recovery
from ..auth import current_user_id
from ..db import get_session
from ..extract import (digital_pages_needing_parse, extract_report,
                       scanned_pages_eligible)
from ..ingest import ingest_report
from ..models import Extraction, Page, Report
from ..schemas import (ExtractQueued, ItemOut, PageItemsOut, ReportDetail,
                       ReportOut)
from ..storage import MIME_SUFFIX, page_image_path, save_upload, upload_path

router = APIRouter(prefix="/reports", tags=["reports"])

ALLOWED_MIME = MIME_SUFFIX
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


@router.post("", response_model=ReportOut, status_code=201)
async def upload_report(
    file: UploadFile,
    background: BackgroundTasks,
    response: Response,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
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
    suffix = ALLOWED_MIME[file.content_type]

    # cache-by-hash: same user + same bytes = the existing report, no rework
    existing = await session.scalar(
        select(Report).where(Report.user_id == user_id,
                             Report.sha256 == sha256)
        .options(selectinload(Report.pages)))
    if existing is not None:
        response.status_code = 200
        if _files_intact(existing, suffix):
            return existing
        # The row survived but its files did not (data dir lost - e.g. a
        # container recreated without a volume, 2026-09-01). The user just
        # handed us the bytes again, so rebuild: pages go (their PNGs and
        # the extraction lineage hanging off them point at files that no
        # longer exist), the upload is stored again and ingestion re-runs
        # exactly like a fresh upload. Same report id, so links stay valid.
        existing.pages.clear()  # delete-orphan cascade removes the rows
        existing.status = "uploaded"
        existing.page_count = None
        existing.error = None
        path = save_upload(sha256, suffix, data)
        await session.commit()
        await session.refresh(existing)
        background.add_task(ingest_report, existing.id, path,
                            file.content_type)
        return existing

    path = save_upload(sha256, suffix, data)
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

    background.add_task(ingest_report, report.id, path, file.content_type)
    return report


def _files_intact(report: Report, suffix: str) -> bool:
    """True when the upload and every rendered page PNG are on disk."""
    if not upload_path(report.sha256, suffix).exists():
        return False
    return all(page_image_path(str(report.id), p.page_index).exists()
               for p in report.pages)


@router.get("", response_model=list[ReportOut])
async def list_reports(
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> list[Report]:
    result = await session.scalars(
        select(Report).where(Report.user_id == user_id)
        .order_by(Report.created_at.desc()))
    return list(result)


@router.get("/{report_id}", response_model=ReportDetail)
async def get_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> Report:
    report = await session.scalar(
        select(Report)
        .where(Report.id == report_id, Report.user_id == user_id)
        .options(selectinload(Report.pages)))
    if report is None:
        raise HTTPException(404, "report not found")
    report.pages.sort(key=lambda p: p.page_index)
    return report


@router.post("/{report_id}/extract", response_model=ExtractQueued,
             status_code=202)
async def queue_extraction(
    report_id: uuid.UUID,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> ExtractQueued:
    """Queue extraction over every eligible page: scanned pages in status
    pending or failed go to the VLM engine (re-runs are safe, lineage is
    append-only); digital pages are parsed from their text layer at
    ingestion and are only re-queued when they lack a valid pdftext
    extraction at the current parser version (zero model cost)."""
    report = await session.scalar(
        select(Report).where(Report.id == report_id,
                             Report.user_id == user_id))
    if report is None:
        raise HTTPException(404, "report not found")
    if report.status in ("uploaded", "processing"):
        # a crash around ingestion strands the report here; past the stale
        # threshold the sweep re-runs ingestion from the stored upload
        swept = await recovery.sweep(report_id)
        if swept["reports_requeued"]:
            raise HTTPException(409, "ingestion had stalled and was "
                                     "re-queued; poll the report, then retry")
    if report.status != "done":
        raise HTTPException(409, f"report is {report.status!r}; wait for "
                                 "ingestion to finish before extracting")
    # pages stranded in 'extracting' by a crash become eligible again
    await recovery.release_stale_pages(session, report_id)
    eligible = 0
    for stmt in (scanned_pages_eligible(report_id),
                 digital_pages_needing_parse(report_id)):
        eligible += await session.scalar(
            select(func.count()).select_from(stmt.subquery())) or 0
    if eligible:
        background.add_task(extract_report, report_id)
    return ExtractQueued(report_id=report_id, queued_pages=eligible)


@router.get("/{report_id}/pages/{page_index}/image",
            response_class=FileResponse, responses={404: {}})
async def get_page_image(
    report_id: uuid.UUID,
    page_index: int,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> FileResponse:
    """The rendered PNG of one page (every page kind is rendered at
    ingestion) - the canvas the 0-1000 item boxes are drawn on. Ownership
    is checked through the report; a page not rendered yet is a 404 the
    client should re-poll, not an error."""
    page = await session.scalar(
        select(Page)
        .join(Report, Page.report_id == Report.id)
        .where(Report.id == report_id, Report.user_id == user_id,
               Page.page_index == page_index))
    if page is None or page.width is None:
        raise HTTPException(404, "page image not found")
    path = page_image_path(str(report_id), page_index)
    if not path.is_file():
        raise HTTPException(404, "page image not found")
    return FileResponse(path, media_type="image/png",
                        headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{report_id}/items", response_model=list[PageItemsOut])
async def get_report_items(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> list[PageItemsOut]:
    """Structured items per page, each from the NEWEST valid extraction of
    that page (append-only lineage: newest valid wins at read time)."""
    report = await session.scalar(
        select(Report).where(Report.id == report_id,
                             Report.user_id == user_id))
    if report is None:
        raise HTTPException(404, "report not found")
    extractions = await session.scalars(
        select(Extraction)
        .join(Page, Extraction.page_id == Page.id)
        .where(Page.report_id == report_id, Extraction.is_valid.is_(True))
        .order_by(Extraction.page_id, Extraction.created_at.desc())
        .distinct(Extraction.page_id)   # Postgres DISTINCT ON: newest per page
        .options(selectinload(Extraction.items),
                 selectinload(Extraction.page)))
    out = [
        PageItemsOut(
            page_id=e.page_id, page_index=e.page.page_index,
            engine=e.engine, model_id=e.model_id,
            prompt_version=e.prompt_version,
            cached=e.cached_from is not None, extracted_at=e.created_at,
            items=[ItemOut.model_validate(i)
                   for i in sorted(e.items, key=lambda i: i.item_index)])
        for e in extractions
    ]
    return sorted(out, key=lambda p: p.page_index)
