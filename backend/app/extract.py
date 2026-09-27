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
4. anonymise (app/redact.py: identifiers painted over, audit on the page
   row) -> engine call on the MASKED image -> contract.validate() (the
   same referee that benchmarked all three engines) -> extraction row +
   flattened extracted_items. Raw model text is kept on disk as evidence,
   like the bench runners' .raw.txt.

Nothing scanned leaves at all without the owner's consent (app/consent.py):
extract_report() checks it before the ladder and leaves the pages pending.

Digital pages (a real text layer) never enter that ladder: app/digital.py
parses the text layer into the same contract at ingestion time, zero
requests, stored as engine "pdftext". extract_report() also re-parses any
digital page that lacks a valid pdftext extraction at the current
PARSER_VERSION - the upgrade and crash-recovery path for that engine.

Extraction lineage is append-only: re-runs add rows, the newest valid one
wins at read time (see the /reports/{id}/items query).
"""

import asyncio
import logging
import uuid

import pdfplumber
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from . import consent, digital, loinc, redact
from .db import SessionLocal
from .models import ExtractedItem, Extraction, Page, Report
from .storage import MIME_SUFFIX, page_image_path, page_raw_path, upload_path
from .vlm.contract import CONTRACT_VERSION, validate
from .vlm.engines import Engine, EngineResult, QuotaExhaustedError, get_engines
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
            loinc_code=loinc.code_for(item["name"], item.get("unit")),
        ))


# ------------------------------------------------------------ digital pages
async def persist_digital(session, page: Page, doc: dict,
                          seconds: float | None = None) -> bool:
    """Store a pdftext contract doc (digital.parse_page output) as a new
    extraction row + items for `page`, judged by the same validate() as
    every engine; sets page.status. Flushes, never commits."""
    audit = doc.pop("_box_audit", None)
    raw = doc.pop("_raw", "")
    errors = validate(doc)
    is_valid = not errors
    extraction = Extraction(
        page_id=page.id, engine=digital.ENGINE_NAME,
        model_id=digital.MODEL_ID, prompt_version=digital.PARSER_VERSION,
        contract_version=str(doc.get("contract_version") or CONTRACT_VERSION),
        is_valid=is_valid, seconds=seconds, payload=doc,
        contract_errors=errors or None, box_audit=audit)
    session.add(extraction)
    await session.flush()
    if is_valid:
        _add_items(session, extraction.id, doc)
    page.status = "extracted" if is_valid else "failed"
    raw_path = page_raw_path(str(page.report_id), page.page_index,
                             digital.ENGINE_NAME)
    await asyncio.to_thread(raw_path.write_text, raw, encoding="utf-8")
    return is_valid


def digital_pages_needing_parse(report_id):
    """Digital pages of a report with no valid pdftext extraction at the
    current parser version (never parsed, crashed mid-ingest, or parsed by
    an older version). Shared by the API count and the worker."""
    parsed = (select(Extraction.id)
              .where(Extraction.page_id == Page.id,
                     Extraction.engine == digital.ENGINE_NAME,
                     Extraction.prompt_version == digital.PARSER_VERSION,
                     Extraction.is_valid.is_(True)))
    return (select(Page)
            .where(Page.report_id == report_id, Page.kind == "digital",
                   ~parsed.exists())
            .order_by(Page.page_index))


def scanned_pages_eligible(report_id):
    return (select(Page)
            .where(Page.report_id == report_id, Page.kind == "scanned",
                   Page.status.in_(("pending", "failed")))
            .order_by(Page.page_index))


async def _reparse_digital(session, report_id, pages: list[Page]) -> None:
    report = await session.get(Report, report_id)
    path = upload_path(report.sha256, MIME_SUFFIX[report.mime_type])
    indexes = [p.page_index for p in pages]
    ids = [p.id for p in pages]   # captured before any rollback expires them

    def parse_all() -> dict[int, dict]:
        with pdfplumber.open(path) as pdf:
            return {i: digital.parse_page(pdf.pages[i], i) for i in indexes}

    try:
        docs = await asyncio.to_thread(parse_all)
        for page in pages:
            await persist_digital(session, page, docs[page.page_index])
    except Exception:
        log.exception("pdftext re-parse failed for report %s", report_id)
        await session.rollback()
        await session.execute(
            update(Page).where(Page.id.in_(ids)).values(status="failed"))
    await session.commit()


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


async def _extract_page(session, page: Page, engines: list[Engine]) -> None:
    """One page through the cost ladder. Raises QuotaExhaustedError with the
    page left pending when every model is out of quota; when every model it
    reached failed, the page is marked failed."""
    engine = engines[0]   # the idempotence and cache checks key on it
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

    # Then the models, main first: each is tried only when the one before
    # could not produce a valid read - an error after its own retries (an
    # outage, a timeout), an answer that fails the contract, or its daily
    # quota spent. Each spends from its own quota_ledger row. The page is
    # masked once and the same masked copy goes to every model.
    image_path = page_image_path(str(page.report_id), page.page_index)
    image_bytes = None
    for n, eng in enumerate(engines):
        last = n == len(engines) - 1
        if not await try_acquire(session, eng.provider, eng.model_id,
                                 eng.daily_limit):
            await session.rollback()  # drop the unspent upsert attempt
            # the rollback expired every loaded object: reload the page
            # before touching it again (async sessions cannot lazy-load)
            await session.refresh(page)
            log.info("page %s: %s/%s at its daily limit%s", page.id,
                     eng.provider, eng.model_id, "" if last else ", next model")
            continue
        # spend + status land together BEFORE the slow model call
        page.status = "extracting"
        await session.commit()

        if image_bytes is None:
            try:
                # the engine only ever sees the MASKED copy (app/redact.py);
                # a redaction failure never falls back to the original
                # bytes, and is not a model problem - no other model is tried
                image_bytes, audit = await redact.for_sending(
                    image_path, page.image_sha256)
                page.redaction = audit
                await session.commit()
            except FileNotFoundError as e:
                # the data dir is gone (container recreated without its
                # volume). Re-uploading the same file rebuilds it.
                log.error("page %s: image missing on disk (%s) - data dir "
                          "lost? re-uploading the same file restores it",
                          page.id, e.filename)
                page.status = "failed"
                await session.commit()
                return
            except Exception:
                log.exception("masking failed on page %s - nothing sent",
                              page.id)
                page.status = "failed"
                await session.commit()
                return

        try:
            result = await eng.extract(image_bytes, "image/png",
                                       page.width or 0, page.height or 0)
        except QuotaExhaustedError:
            # the provider knows better than our ledger
            log.info("page %s: %s says its daily quota is spent", page.id,
                     eng.model_id)
            continue
        except Exception:
            log.exception("engine %s/%s failed on page %s%s", eng.name,
                          eng.model_id, page.id,
                          "" if last else " - trying the next model")
            if last:
                page.status = "failed"
                await session.commit()
                return
            continue

        if await _persist_result(session, page, eng, result):
            page.status = "extracted"
            await session.commit()
            return
        log.warning("page %s: %s/%s answer failed the contract%s", page.id,
                    eng.name, eng.model_id,
                    "" if last else " - trying the next model")
        if last:
            page.status = "failed"
            await session.commit()
            return
        await session.commit()   # keep the invalid row: the audit trail

    # every model was at its daily limit: the page waits for the reset
    page.status = "pending"
    await session.commit()
    raise QuotaExhaustedError("every extraction model is at its daily limit")


async def extract_report(report_id, engine: Engine | None = None) -> None:
    """Background task: re-parse digital pages that need it (zero cost),
    then run every eligible scanned page through the engines (main, then the
    backup). Failed pages are re-eligible (append-only makes re-runs safe)."""
    engines = [engine] if engine is not None else get_engines()
    async with SessionLocal() as session:
        digital_pages = list(await session.scalars(
            digital_pages_needing_parse(report_id)))
        if digital_pages:
            await _reparse_digital(session, report_id, digital_pages)
        pages = list(await session.scalars(scanned_pages_eligible(report_id)))
        if not pages:
            return
        # scanned pages leave the server (masked) - only with the owner's
        # consent, checked HERE and not just at the endpoint: consent can
        # be withdrawn between queueing and running, and auto-extract has
        # no endpoint at all. Without it the pages simply stay pending.
        report = await session.get(Report, report_id)
        if report is None or report.is_deleted:
            return   # deleted after queueing: nothing more is sent
        if not await consent.has_consent(session, report.user_id):
            log.info("report %s: %d scanned page(s) left pending - no "
                     "consent to send", report_id, len(pages))
            return
        for page in pages:
            try:
                await _extract_page(session, page, engines)
            except QuotaExhaustedError as e:
                log.warning("stopping extraction of report %s: %s",
                            report_id, e)
                return  # remaining pages stay pending for the next run
            except (StaleDataError, IntegrityError):
                # the rows went away under the task (reports are only
                # soft-deleted by the API, so this is a manual cleanup)
                log.warning("report %s rows vanished mid-read; stopping",
                            report_id)
                return
