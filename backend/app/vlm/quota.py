"""Quota ledger enforcement - load-bearing at Gemini's measured 20
requests/day/model free tier (vlm/README.md section 5c).

try_acquire() spends one request atomically: a single Postgres upsert whose
UPDATE is guarded by `requests_used < limit`, so concurrent background tasks
can never double-spend past the limit - the row either increments and
returns, or the WHERE fails and no row comes back (= quota exhausted).

quota_date is the PACIFIC calendar day: Gemini resets at midnight Pacific,
and counting against any other day would leak requests across resets.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import QuotaLedger

PACIFIC = ZoneInfo("America/Los_Angeles")


def quota_day() -> date:
    return datetime.now(PACIFIC).date()


async def try_acquire(session: AsyncSession, provider: str, model: str,
                      limit: int) -> bool:
    """Spend one request against today's ledger row. True = granted.
    Does not commit - the caller owns the transaction, so the spend lands
    together with the work it paid for."""
    if limit <= 0:
        return False
    stmt = (
        insert(QuotaLedger)
        .values(provider=provider, model=model, quota_date=quota_day(),
                requests_used=1)
        .on_conflict_do_update(
            index_elements=["provider", "model", "quota_date"],
            set_={"requests_used": QuotaLedger.requests_used + 1},
            where=QuotaLedger.requests_used < limit,
        )
        .returning(QuotaLedger.requests_used)
    )
    return (await session.scalar(stmt)) is not None
