"""Extraction orchestration: scanned pages `pending` -> contract rows.

Per page, in cost order (PROJECT_OVERVIEW section 4b - every step exists to
avoid the next, because the precision path is 20 requests/day):

1. idempotence - the page already has a valid extraction for this
   engine/prompt: just mark it extracted, zero work.
2. cache-by-hash - ANY page with the same image_sha256 has one: copy the
   payload into a new append-only row (cached_from lineage), zero requests.
3. quota - atomically spend one quota_ledger slot; exhausted means the page
   STAYS pending (a later run picks it up after the Pacific-midnight reset),
   never failed.
4. engine call -> contract.validate() (the same referee that benchmarked all
   three engines) -> extraction row + flattened extracted_items. Raw model
   text is kept on disk as evidence, like the bench runners' .raw.txt.

Extraction lineage is append-only: re-runs add rows, the newest valid one
wins at read time (see the /reports/{id}/items query).
"""

import asyncio
import logging
import uuid

from sqlalchemy import select

from .db import SessionLocal
from .models import ExtractedItem, Extraction, Page
from .storage import page_image_path, page_raw_path
from .vlm.contract import CONTRACT_VERSION, validate
from .vlm.engines import Engine, EngineResult, GeminiEngine, QuotaExhaustedError
from .vlm.quota import try_acquire

log = logging.getLogger(__name__)


def _add_items(session, extraction_id: uuid.UUID, payload: dict) -> None:
    for i, item in enumerate(payload.get("items", [])):
        session.add(ExtractedItem(
            extraction_id=extraction_id, item_index=i,
            kind=item["kind"], name=item["name"], value=item.get("value"),
            unit=item.get("unit"), ref_low=item.get("ref_low"),
            ref_high=item.get("ref_high"), box=item["box"],
            confidence=item.get("confidence"), raw_text=item.get("raw_text"),
        ))


async def _has_valid_extraction(session, page_id, engine: Engine) -> bool:
    return await session.scalar(
        select(Extraction.id)
        .where(Extraction.page_id == page_id,
               Extraction.engine == engine.name,
               Extraction.prompt_version == engine.prompt_version,
               Extraction.is_valid.is_(True))
        .limit(1)) is not None


async def _cache_source(session, page: Page, engine: Engine) -> Extraction | None:
    """A valid extraction of the SAME image bytes from any other page."""
    if not page.image_sha256:
        return None
    return await session.scalar(
        select(Extraction)
        .join(Page, Extraction.page_id == Page.id)
        .where(Page.image_sha256 == page.image_sha256,
               Extraction.page_id != page.id,
               Extraction.engine == engine.name,
               Extraction.prompt_version == engine.prompt_version,
               Extraction.is_valid.is_(True))
        .order_by(Extraction.created_at.desc())
        .limit(1))


async def _persist_result(session, page: Page, engine: Engine,
                          result: EngineResult) -> bool:
    if result.parsed is None:
        errors = [f"no parseable output: {result.parse_error}"]
    else:
        errors = validate(result.parsed)
    is_valid = not errors
    extraction = Extraction(
        page_id=page.id, engine=engine.name, model_id=engine.model_id,
        prompt_version=engine.prompt_version,
        contract_version=str((result.parsed or {}).get("contract_version")
                             or CONTRACT_VERSION),
        is_valid=is_valid, seconds=result.seconds,
        payload=result.parsed or {},
        contract_errors=errors or None, box_audit=result.box_audit)
    session.add(extraction)
    await session.flush()
    if is_valid:
        _add_items(session, extraction.id, result.parsed)
    raw_path = page_raw_path(str(page.report_id), page.page_index, engine.name)
    await asyncio.to_thread(raw_path.write_text, result.raw, encoding="utf-8")
    return is_valid


async def _extract_page(session, page: Page, engine: Engine) -> None:
    """One page through the cost ladder. Raises QuotaExhaustedError with the
    page left pending; any other engine failure marks the page failed."""
    # Re-check status right before working: a second queued task (double
    # POST /extract) must not re-spend quota on a page another task already
    # picked up. (A crash mid-call can strand a page in 'extracting' - a
    # recovery sweep is a later slice.)
    await session.refresh(page)
    if page.status not in ("pending", "failed"):
        return
    if await _has_valid_extraction(session, page.id, engine):
        page.status = "extracted"
        await session.commit()
        return

    src = await _cache_source(session, page, engine)
    if src is not None:
        extraction = Extraction(
            page_id=page.id, engine=src.engine, model_id=src.model_id,
            prompt_version=src.prompt_version,
            contract_version=src.contract_version, is_valid=True,
            seconds=None, payload=src.payload,
            contract_errors=None, box_audit=src.box_audit,
            cached_from=src.id)
        session.add(extraction)
        await session.flush()
        _add_items(session, extraction.id, src.payload)
        page.status = "extracted"
        await session.commit()
        return

    if not await try_acquire(session, engine.provider, engine.model_id,
                             engine.daily_limit):
        await session.rollback()  # drop the unspent upsert attempt
        raise QuotaExhaustedError(
            f"{engine.provider}/{engine.model_id} ledger at daily limit "
            f"{engine.daily_limit}")
    # spend + status land together BEFORE the slow model call
    page.status = "extracting"
    await session.commit()

    image_path = page_image_path(str(page.report_id), page.page_index)
    try:
        image_bytes = await asyncio.to_thread(image_path.read_bytes)
        result = await engine.extract(image_bytes, "image/png",
                                      page.width or 0, page.height or 0)
    except QuotaExhaustedError:
        page.status = "pending"  # provider knows better than our ledger
        await session.commit()
        raise
    except Exception:
        log.exception("engine %s failed on page %s", engine.name, page.id)
        page.status = "failed"
        await session.commit()
        return

    is_valid = await _persist_result(session, page, engine, result)
    page.status = "extracted" if is_valid else "failed"
    await session.commit()


async def extract_report(report_id, engine: Engine | None = None) -> None:
    """Background task: run every eligible page of a report through the
    engine. Failed pages are re-eligible (append-only makes re-runs safe)."""
    engine = engine or GeminiEngine()
    async with SessionLocal() as session:
        pages = list(await session.scalars(
            select(Page)
            .where(Page.report_id == report_id,
                   Page.kind == "scanned",
                   Page.status.in_(("pending", "failed")))
            .order_by(Page.page_index)))
        for page in pages:
            try:
                await _extract_page(session, page, engine)
            except QuotaExhaustedError as e:
                log.warning("stopping extraction of report %s: %s",
                            report_id, e)
                return  # remaining pages stay pending for the next run
