"""Verify-and-correct: reading the item_reviews lineage.

Extraction output is never edited. A user decision is an append-only
item_reviews row; the newest one per item wins, and 'reset' (or no row)
means the value is still unreviewed. `effective()` turns an extracted item
plus its newest review into what every downstream consumer should see.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ExtractedItem, Extraction, ItemReview

FIELDS = ("name", "value", "unit", "ref_low", "ref_high")
TRUSTED = ("confirmed", "corrected")


@dataclass(frozen=True)
class ReviewedValue:
    status: str                  # unreviewed | confirmed | corrected | rejected
    kind: str
    name: str
    value: str | None
    unit: str | None
    ref_low: str | None
    ref_high: str | None
    reviewed_at: datetime | None
    kept_unusual: bool = False   # kept as printed past the plausibility warning


async def latest_reviews(session: AsyncSession,
                         item_ids: list[uuid.UUID]) -> dict[uuid.UUID, ItemReview]:
    if not item_ids:
        return {}
    rows = await session.scalars(
        select(ItemReview)
        .where(ItemReview.item_id.in_(item_ids))
        .order_by(ItemReview.item_id, ItemReview.created_at.desc())
        .distinct(ItemReview.item_id))   # Postgres DISTINCT ON: newest per item
    return {r.item_id: r for r in rows}


def effective(item: ExtractedItem, review: ItemReview | None) -> ReviewedValue:
    if review is None or review.action == "reset":
        return ReviewedValue("unreviewed", item.kind, item.name, item.value,
                             item.unit, item.ref_low, item.ref_high, None)
    src = review if review.action == "corrected" else item
    return ReviewedValue(review.action, item.kind, src.name or item.name,
                         src.value, src.unit, src.ref_low, src.ref_high,
                         review.created_at, bool(review.kept_unusual))


async def current_extraction_id(session: AsyncSession,
                                page_id: uuid.UUID) -> uuid.UUID | None:
    """The extraction a page's values are read from (newest valid) - the
    same rule as GET /reports/{id}/items. Reviews on a superseded
    extraction's items are refused: the user must check the new read."""
    return await session.scalar(
        select(Extraction.id)
        .where(Extraction.page_id == page_id, Extraction.is_valid.is_(True))
        .order_by(Extraction.created_at.desc())
        .limit(1))
