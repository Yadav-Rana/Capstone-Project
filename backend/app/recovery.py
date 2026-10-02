"""Recovery of work stranded by a crash or restart.

Two states are written BEFORE slow work and only cleared AFTER it, so a
process dying in between leaves them forever:

- pages.status = "extracting": set (with the quota slot) right before the
  model call (app/extract.py). Stale ones go back to "pending" - the spent
  slot stays spent (the ledger is honest; the provider was billed), and the
  next POST /extract re-runs the page (append-only lineage, nothing lost).
- reports.status = "processing": set right before ingestion. Ingestion
  commits all of a report's pages in one transaction, so a stalled report
  has no pages (or must have none): drop leftovers and re-run ingestion
  from the content-addressed upload on disk. A report still "uploaded"
  that long is the same failure one step earlier (the task died before
  its first commit) and gets the same remedy.

"Stale" = updated_at older than STALE_AFTER_S, which MUST exceed the
longest legitimate call (Gemini requests time out at 300 s) so a live task
is never flipped under its feet; startup enforces that for prod.

The sweep runs at startup, every RECOVERY_INTERVAL_S, and scoped to one
report on POST /extract (so a user's retry works without a restart).
Re-ingestion is scheduled with asyncio tasks rather than FastAPI
BackgroundTasks, because the latter are dropped when a request ends in an
HTTPException - and the /extract path reports the re-queue as a 409.
"""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete, func, select, update

from . import account
from .config import get_settings
from .db import SessionLocal
from .ingest import ingest_report
from .models import Page, Report
from .storage import MIME_SUFFIX, upload_path

log = logging.getLogger(__name__)

ENGINE_CALL_TIMEOUT_S = 300   # the Gemini httpx timeout in vlm/engines.py

_tasks: set[asyncio.Task] = set()   # keep fire-and-forget tasks referenced


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _cutoff():
    return func.now() - timedelta(seconds=get_settings().stale_after_s)


async def release_stale_pages(session, report_id=None) -> int:
    """extracting -> pending for pages older than the threshold. Commits."""
    stmt = (update(Page)
            .where(Page.status == "extracting", Page.updated_at < _cutoff())
            .values(status="pending"))
    if report_id is not None:
        stmt = stmt.where(Page.report_id == report_id)
    result = await session.execute(stmt)
    await session.commit()
    if result.rowcount:
        log.warning("recovery: released %d stale extracting page(s)%s",
                    result.rowcount,
                    f" of report {report_id}" if report_id else "")
    return result.rowcount


async def requeue_stale_reports(session, report_id=None) -> int:
    """Reports stuck in 'processing' past the threshold: drop any partial
    pages, reset to 'uploaded' and re-run ingestion from the stored upload.
    Commits before scheduling so a second sweep cannot double-queue."""
    # 'uploaded' that old means the ingestion task never got to its first
    # commit (DB hiccup right after the upload response) - same remedy
    stmt = select(Report).where(Report.status.in_(("uploaded", "processing")),
                                Report.is_deleted.is_(False),
                                Report.updated_at < _cutoff())
    if report_id is not None:
        stmt = stmt.where(Report.id == report_id)
    reports = list(await session.scalars(stmt))
    jobs = []
    for r in reports:
        await session.execute(delete(Page).where(Page.report_id == r.id))
        r.status = "uploaded"          # ingest_report flips it to processing
        jobs.append((r.id, upload_path(r.sha256, MIME_SUFFIX[r.mime_type]),
                     r.mime_type))
    await session.commit()
    for rid, path, mime in jobs:
        log.warning("recovery: re-queued stalled ingestion of report %s", rid)
        _spawn(ingest_report(rid, path, mime))
    return len(jobs)


async def sweep(report_id=None) -> dict:
    """One pass over both stranded states; safe to call concurrently."""
    async with SessionLocal() as session:
        pages = await release_stale_pages(session, report_id)
        reports = await requeue_stale_reports(session, report_id)
    result = {"pages_released": pages, "reports_requeued": reports}
    if report_id is None:
        # deletion-request mails that failed or waited for a key
        result["deletion_mails_sent"] = await account.notify_pending()
    return result


async def periodic_sweep() -> None:
    """Lifespan task: sweep at startup and then every RECOVERY_INTERVAL_S.
    A DB hiccup (Neon cold start) is logged, never fatal."""
    interval = get_settings().recovery_interval_s
    while True:
        try:
            result = await sweep()
            if any(result.values()):
                log.info("recovery sweep: %s", result)
        except Exception:
            log.exception("recovery sweep failed; retrying in %ss", interval)
        await asyncio.sleep(interval)
