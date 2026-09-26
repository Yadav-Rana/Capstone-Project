"""Report upload + status endpoints.

Every endpoint is scoped to the caller: user_id comes from the verified
Neon Auth bearer token (app/auth.py) and every query filters on it, so a
foreign report id is a 404, never a leak.
"""

import asyncio
import hashlib
import logging
import shutil
import uuid
from datetime import timedelta
from pathlib import Path

from fastapi import (APIRouter, BackgroundTasks, Depends, HTTPException,
                     Query, Response, UploadFile)
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import (consent, explain, glossary, loinc, plausibility, recovery,
               redact)
from ..auth import current_user_id
from ..config import get_settings
from ..db import get_read_session, get_session
from ..extract import (digital_pages_needing_parse, extract_report,
                       scanned_pages_eligible)
from ..ingest import ingest_report
from ..models import ExtractedItem, Extraction, ItemReview, Page, Report
from ..review import FIELDS, current_extraction_id, effective, latest_reviews
from ..schemas import (CheckOut, ConfirmPageOut, ExplanationOut,
                       ExplanationResultOut, ExtractQueued, ItemOut, Locale,
                       PageItemsOut, ReportDetail, ReportOut, ReviewIn,
                       ReviewOut)
from ..storage import (MIME_SUFFIX, page_dir, page_image_path, save_upload,
                       upload_path)
from .glossary import entry_out

log = logging.getLogger(__name__)

router = APIRouter(prefix="/reports", tags=["reports"])

ALLOWED_MIME = MIME_SUFFIX
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
# the 403 detail the frontend matches on to show the consent screen
CONSENT_REQUIRED = ("consent required: scanned pages are sent (masked) to "
                    "an outside AI service to be read, and this account has "
                    "not agreed to that")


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
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> list[Report]:
    result = await session.scalars(
        select(Report).where(Report.user_id == user_id)
        .order_by(Report.created_at.desc()))
    return list(result)


@router.get("/{report_id}", response_model=ReportDetail)
async def get_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_read_session),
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


@router.delete("/{report_id}", status_code=204, response_class=Response)
async def delete_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> Response:
    """Delete a report and everything read from it: pages, every
    extraction, the values and the user's checks on them (FK cascade), and
    the files - the page images, the raw model text, the upload and the
    masked copies sent to the AI service, each unless another report still
    uses the same bytes (storage is content-addressed). Trends, precaution
    cards and the doctor summary are computed at read time, so the next
    read no longer sees it.

    Refused (409) while the report is being worked on - ingestion or a page
    being read - because that work would write into a report that no longer
    exists; work stranded by a crash (older than the recovery threshold)
    does not block."""
    # Two statements (Neon is ~260 ms away per round trip). The first
    # takes a row lock, so two deletes of one report queue up - the second
    # then finds nothing (404) instead of racing over the files - and
    # reads what the checks and the file cleanup need alongside it.
    fresh = func.now() - timedelta(seconds=get_settings().stale_after_s)
    row = (await session.execute(
        select(Report.sha256, Report.mime_type,
               Report.status.in_(("uploaded", "processing"))
               & (Report.updated_at >= fresh),
               select(func.count()).select_from(Page)
               .where(Page.report_id == Report.id,
                      Page.status == "extracting", Page.updated_at >= fresh)
               .scalar_subquery(),
               select(func.array_agg(Page.image_sha256))
               .where(Page.report_id == Report.id,
                      Page.image_sha256.is_not(None))
               .scalar_subquery())
        .where(Report.id == report_id, Report.user_id == user_id)
        .with_for_update(of=Report))).first()
    if row is None:
        raise HTTPException(404, "report not found")
    sha256, mime_type, ingesting, working, page_hashes = row
    if working or ingesting:
        raise HTTPException(409, "this report is still being read - delete "
                                 "it once that finishes")

    hashes = set(page_hashes or ())
    # The delete runs as a CTE of the second statement. The database
    # cascades pages -> extractions -> items -> reviews (ON DELETE
    # CASCADE) instead of the ORM loading every row; the rest of the
    # statement sees the table as it was before the delete, hence the
    # "another report" filters. Content-addressed files stay while any
    # other row (any user) points at the same bytes.
    gone = (delete(Report).where(Report.id == report_id)
            .returning(Report.id).cte("gone"))
    _, upload_shared, sent_shared = (await session.execute(select(
        select(func.count()).select_from(gone).scalar_subquery(),
        select(func.count()).select_from(Report)
        .where(Report.sha256 == sha256, Report.id != report_id)
        .scalar_subquery(),
        select(func.array_agg(Page.image_sha256))
        .where(Page.image_sha256.in_(hashes), Page.report_id != report_id)
        .scalar_subquery()))).one()
    await session.commit()

    # files go only after the rows are gone for good: a failed commit
    # leaves everything as it was, a failed unlink only leaves an orphan
    upload = upload_path(sha256, MIME_SUFFIX.get(mime_type, ""))
    paths = [] if upload_shared else [upload]
    for h in hashes - set(sent_shared or ()):
        sent = redact.sent_path(h)
        paths += [sent, sent.with_suffix(".json")]
    await asyncio.to_thread(_remove_files, page_dir(str(report_id)), paths)
    return Response(status_code=204)


def _remove_files(pages: Path, paths: list[Path]) -> None:
    if pages.exists():
        shutil.rmtree(pages, onerror=lambda *a: log.error(
            "could not remove %s", a[1]))
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.exception("could not remove %s", path)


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
    scanned = await session.scalar(select(func.count()).select_from(
        scanned_pages_eligible(report_id).subquery())) or 0
    digital = await session.scalar(select(func.count()).select_from(
        digital_pages_needing_parse(report_id).subquery())) or 0
    # scanned pages leave the server (masked, app/redact.py) and that needs
    # the owner's consent (app/consent.py); digital pages are parsed here
    # and never do, so they are re-queued regardless
    if scanned and not await consent.has_consent(session, user_id):
        raise HTTPException(403, CONSENT_REQUIRED)
    eligible = scanned + digital
    if eligible:
        background.add_task(extract_report, report_id)
    return ExtractQueued(report_id=report_id, queued_pages=eligible)


@router.get("/{report_id}/pages/{page_index}/image",
            response_class=FileResponse, responses={404: {}})
async def get_page_image(
    report_id: uuid.UUID,
    page_index: int,
    sent: bool = Query(False, description="the masked copy that was sent "
                                          "to the AI service instead"),
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> FileResponse:
    """The rendered PNG of one page (every page kind is rendered at
    ingestion) - the canvas the 0-1000 item boxes are drawn on. Ownership
    is checked through the report; a page not rendered yet is a 404 the
    client should re-poll, not an error. `sent=true` returns what actually
    left the server for this page (app/redact.py), 404 until it has."""
    page = await session.scalar(
        select(Page)
        .join(Report, Page.report_id == Report.id)
        .where(Report.id == report_id, Report.user_id == user_id,
               Page.page_index == page_index))
    if page is None or page.width is None:
        raise HTTPException(404, "page image not found")
    if sent:
        if not page.redaction or not page.image_sha256:
            raise HTTPException(404, "this page has not been sent anywhere")
        path = redact.sent_path(page.image_sha256)
    else:
        path = page_image_path(str(report_id), page_index)
    if not path.is_file():
        raise HTTPException(404, "page image not found")
    return FileResponse(path, media_type="image/png",
                        headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{report_id}/items", response_model=list[PageItemsOut])
async def get_report_items(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> list[PageItemsOut]:
    """Structured items per page, each from the NEWEST valid extraction of
    that page (append-only lineage: newest valid wins at read time), with
    each item's review verdict and effective (possibly corrected) fields."""
    report = await session.scalar(
        select(Report).where(Report.id == report_id,
                             Report.user_id == user_id))
    if report is None:
        raise HTTPException(404, "report not found")
    extractions = list(await session.scalars(
        select(Extraction)
        .join(Page, Extraction.page_id == Page.id)
        .where(Page.report_id == report_id, Extraction.is_valid.is_(True))
        .order_by(Extraction.page_id, Extraction.created_at.desc())
        .distinct(Extraction.page_id)   # Postgres DISTINCT ON: newest per page
        .options(selectinload(Extraction.items),
                 selectinload(Extraction.page))))
    reviews = await latest_reviews(
        session, [i.id for e in extractions for i in e.items])
    out = [
        PageItemsOut(
            page_id=e.page_id, page_index=e.page.page_index,
            engine=e.engine, model_id=e.model_id,
            prompt_version=e.prompt_version,
            cached=e.cached_from is not None, extracted_at=e.created_at,
            items=[_item_out(i, reviews.get(i.id))
                   for i in sorted(e.items, key=lambda i: i.item_index)])
        for e in extractions
    ]
    return sorted(out, key=lambda p: p.page_index)


def _item_out(item: ExtractedItem, review: ItemReview | None) -> ItemOut:
    out = _review_out(item, review)
    # the code follows the checked name, so a corrected name regroups the value
    return ItemOut.model_validate(item).model_copy(update={
        "review": out, "loinc_code": loinc.code_for(out.name, out.unit)})


def _review_out(item: ExtractedItem, review: ItemReview | None) -> ReviewOut:
    v = effective(item, review)
    check = plausibility.check_value(v)
    return ReviewOut(status=v.status, name=v.name, value=v.value,
                     unit=v.unit, ref_low=v.ref_low, ref_high=v.ref_high,
                     reviewed_at=v.reviewed_at,
                     check=CheckOut(**check.as_dict()) if check else None,
                     kept_unusual=v.kept_unusual and check is not None)


def _clean(text: str | None) -> str | None:
    text = text.strip() if text is not None else None
    return text or None


@router.post("/{report_id}/items/{item_id}/review", response_model=ReviewOut)
async def review_item(
    report_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ReviewIn,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> ReviewOut:
    """Verify-and-correct, one value: confirm it, correct it, reject it (not
    on the report / misread beyond repair) or reset it to unreviewed. Adds
    an item_reviews row - the extracted value itself is never changed."""
    found = (await session.execute(
        select(ExtractedItem, Extraction.page_id)
        .join(Extraction, ExtractedItem.extraction_id == Extraction.id)
        .join(Page, Extraction.page_id == Page.id)
        .join(Report, Page.report_id == Report.id)
        .where(Report.id == report_id, Report.user_id == user_id,
               ExtractedItem.id == item_id))).first()
    if found is None:
        raise HTTPException(404, "value not found")
    item, page_id = found
    if item.extraction_id != await current_extraction_id(session, page_id):
        raise HTTPException(409, "this page was read again since - reload "
                                 "and check the new values")

    fields = {f: getattr(item, f) for f in FIELDS}
    action = body.action
    if action == "corrected":
        for f in FIELDS:
            if f in body.model_fields_set:
                fields[f] = _clean(getattr(body, f))
        if not fields["name"]:
            raise HTTPException(422, "a value needs a test name")
        if all(fields[f] == getattr(item, f) for f in FIELDS):
            action = "confirmed"   # saved unchanged = the user confirmed it

    kept = False
    if action in ("confirmed", "corrected"):
        check = plausibility.check_item(kind=item.kind, **fields)
        if check is not None and not body.keep_unusual:
            # the frontend asks the user to look again and can resend with
            # keep_unusual; the detail carries what it needs to say why
            raise HTTPException(422, {
                "code": "implausible",
                "message": ("this value cannot be real as it reads - check "
                            "it against the paper, or send keep_unusual to "
                            "keep it as printed"),
                "check": check.as_dict()})
        kept = check is not None

    review = ItemReview(item_id=item.id, user_id=user_id, action=action,
                        kept_unusual=kept, **fields)
    session.add(review)
    await session.commit()
    await session.refresh(review)
    return _review_out(item, review)


@router.post("/{report_id}/pages/{page_index}/confirm",
             response_model=ConfirmPageOut)
async def confirm_page(
    report_id: uuid.UUID,
    page_index: int,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> ConfirmPageOut:
    """Confirm every still-unreviewed value on a page in one go (values the
    user already corrected or rejected keep their verdict)."""
    page = await session.scalar(
        select(Page)
        .join(Report, Page.report_id == Report.id)
        .where(Report.id == report_id, Report.user_id == user_id,
               Page.page_index == page_index))
    if page is None:
        raise HTTPException(404, "page not found")
    extraction_id = await current_extraction_id(session, page.id)
    if extraction_id is None:
        raise HTTPException(409, "this page has no values to confirm yet")
    items = list(await session.scalars(
        select(ExtractedItem).where(ExtractedItem.extraction_id == extraction_id)))
    reviews = await latest_reviews(session, [i.id for i in items])
    confirmed = needs_look = 0
    for item in items:
        latest = reviews.get(item.id)
        if latest is None or latest.action == "reset":
            # a value that cannot be real is never confirmed in bulk: the
            # user has to look at it on its own
            if plausibility.check_value(item) is not None:
                needs_look += 1
                continue
            session.add(ItemReview(
                item_id=item.id, user_id=user_id, action="confirmed",
                **{f: getattr(item, f) for f in FIELDS}))
            confirmed += 1
    await session.commit()
    return ConfirmPageOut(confirmed=confirmed, needs_look=needs_look)


@router.get("/{report_id}/items/{item_id}/explanation",
            response_model=ExplanationOut)
async def explain_item(
    report_id: uuid.UUID,
    item_id: uuid.UUID,
    locale: Locale = Query("en"),
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> ExplanationOut:
    """Plain-language explanation of one value (app/explain.py): the vetted
    glossary entry for its LOINC code, plus - ONLY once the value is
    confirmed or corrected - how it compares with the range printed on
    this report and the matching glossary paragraph. Unchecked or rejected
    values get the description alone. 404 when the checked name is not in
    the catalogue (never a guess); 409 when the page was read again."""
    found = (await session.execute(
        select(ExtractedItem, Extraction.page_id)
        .join(Extraction, ExtractedItem.extraction_id == Extraction.id)
        .join(Page, Extraction.page_id == Page.id)
        .join(Report, Page.report_id == Report.id)
        .where(Report.id == report_id, Report.user_id == user_id,
               ExtractedItem.id == item_id))).first()
    if found is None:
        raise HTTPException(404, "value not found")
    item, page_id = found
    if item.extraction_id != await current_extraction_id(session, page_id):
        raise HTTPException(409, "this page was read again since - reload "
                                 "and check the new values")
    reviews = await latest_reviews(session, [item.id])
    value = effective(item, reviews.get(item.id))
    ex = explain.explain(value, locale)
    if ex is None:
        raise HTTPException(404, "this test is not in the glossary yet")
    result = None
    if ex.checked:
        result = ExplanationResultOut(flag=ex.flag, value=value.value,
                                      unit=value.unit, ref_low=value.ref_low,
                                      ref_high=value.ref_high,
                                      meaning=ex.meaning)
    return ExplanationOut(code=ex.code, checked=ex.checked,
                          version=glossary.VERSION,
                          entry=entry_out(ex.entry), result=result)
