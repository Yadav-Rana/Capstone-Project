"""Longitudinal series: one line per LOINC-coded test across every report.

This is the payoff of normalization (PROJECT_OVERVIEW section 3, the
thesis core): "S. Creatinine" from one lab and "CREAT" from another land on
the same series, in one canonical unit. Only CHECKED values are used
(confirmed or corrected - the same rule as the precaution layer); the
response also says how many values still wait to be checked, which names are
not grouped yet, and how many points were left out because their printed
unit is not one the test is known to come in (never plotted on a wrong
scale).
"""

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from . import loinc, plausibility
from .models import Extraction, Page, Report
from .predictions.values import parse_number, parse_report_date
from .review import TRUSTED, effective, latest_reviews

CATEGORY_ORDER = ("sugar", "lipids", "blood_count", "kidney", "liver",
                  "thyroid", "electrolytes", "vitamins")


@dataclass
class Point:
    at: datetime
    value: float
    ref_low: float | None
    ref_high: float | None
    report_id: uuid.UUID
    flag: str                   # in | low | high | none (vs the printed range)


@dataclass
class Series:
    code: str
    name: str
    category: str
    unit: str
    points: list[Point]


@dataclass
class Trends:
    series: list[Series]
    unmapped: list[tuple[str, int]]
    unchecked: int
    skipped_units: int
    skipped_unusual: int = 0


def range_flag(value: float, lo: float | None, hi: float | None) -> str:
    if lo is None and hi is None:
        return "none"
    if lo is not None and value < lo:
        return "low"
    if hi is not None and value > hi:
        return "high"
    return "in"


def _convert(code: str, raw: str | None, unit: str | None) -> float | None:
    number = parse_number(raw)
    return None if number is None else loinc.to_canonical(code, number, unit)


async def build_trends(session: AsyncSession, user_id: str) -> Trends:
    extractions = list(await session.scalars(
        select(Extraction)
        .join(Page, Extraction.page_id == Page.id)
        .join(Report, Page.report_id == Report.id)
        .where(Report.user_id == user_id, Report.is_deleted.is_(False), Extraction.is_valid.is_(True))
        .order_by(Extraction.page_id, Extraction.created_at.desc())
        .distinct(Extraction.page_id)   # newest valid read per page
        # page + report ride along in the same SELECT (two fewer ~260 ms
        # round trips to Neon); items stay a second query
        .options(selectinload(Extraction.items),
                 joinedload(Extraction.page).joinedload(Page.report))))
    reviews = await latest_reviews(
        session, [i.id for e in extractions for i in e.items])

    points: dict[str, list[Point]] = defaultdict(list)
    unmapped: Counter[str] = Counter()
    unchecked = skipped = unusual = 0
    for e in extractions:
        report = e.page.report
        raw_date = ((e.payload or {}).get("page") or {}).get("report_date")
        at = parse_report_date(raw_date, report.created_at)
        for item in e.items:
            if item.kind != "lab_test":
                continue
            v = effective(item, reviews.get(item.id))
            if v.status not in TRUSTED:
                if v.status == "unreviewed":
                    unchecked += 1
                continue
            code = loinc.code_for(v.name, v.unit)
            if code is None:
                unmapped[v.name.strip()] += 1
                continue
            check = plausibility.check_value(v)
            if check is not None and check.problem == "impossible":
                # kept as printed by the user, but it cannot be real: one
                # misread point would wreck the scale of the whole chart
                unusual += 1
                continue
            value = _convert(code, v.value, v.unit)
            if value is None:
                # a number in a unit we cannot place on this test's scale
                if parse_number(v.value) is not None:
                    skipped += 1
                continue
            lo = _convert(code, v.ref_low, v.unit)
            hi = _convert(code, v.ref_high, v.unit)
            if check is not None:   # range_reversed: no usable range
                lo = hi = None
            points[code].append(Point(at=at, value=round(value, 4),
                                      ref_low=lo, ref_high=hi,
                                      report_id=report.id,
                                      flag=range_flag(value, lo, hi)))

    series = []
    for code, pts in points.items():
        test = loinc.BY_CODE[code]
        pts.sort(key=lambda p: p.at)
        series.append(Series(code=code, name=test.name, category=test.category,
                             unit=test.unit, points=pts))
    series.sort(key=lambda s: (CATEGORY_ORDER.index(s.category), s.name))
    return Trends(series=series,
                  unmapped=sorted(unmapped.items(), key=lambda kv: (-kv[1], kv[0])),
                  unchecked=unchecked, skipped_units=skipped,
                  skipped_unusual=unusual)
