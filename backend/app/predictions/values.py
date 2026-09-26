"""Gather the prediction inputs a user has accumulated.

Sources, per PLAN.md section 7: lab values read from reports (newest valid
extraction per page - the same read path as GET /reports/{id}/items),
vitals from the logging slice, and the optional health profile. Values are
stored as printed TEXT (transcribe-never-normalize), so numeric casting
and unit handling happen here, at read time.

Lab values count only once the user has checked them (verify-and-correct,
app/review.py): confirmed values as extracted, corrected values with the
user's fields, and nothing that is unreviewed or rejected - PLAN.md section
7's "never predicts from unverified extractions".
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from ..models import Extraction, HealthProfile, Page, Report, VitalLog
from ..review import TRUSTED, ReviewedValue, effective, latest_reviews

# unit conversion factors to the series' canonical unit (mg/dL)
GLUCOSE_MGDL_PER_MMOL = 18.016
CHOL_MGDL_PER_MMOL = 38.67


@dataclass(frozen=True)
class SeriesPoint:
    at: datetime
    value: float
    value2: float | None = None      # BP diastolic
    ref_low: float | None = None
    ref_high: float | None = None
    source: str = "report"           # report | vital


@dataclass
class PredictionInputs:
    profile: HealthProfile | None = None
    glucose_fasting: list[SeriesPoint] = field(default_factory=list)  # mg/dL
    hba1c: list[SeriesPoint] = field(default_factory=list)            # %
    total_chol: list[SeriesPoint] = field(default_factory=list)       # mg/dL
    bp: list[SeriesPoint] = field(default_factory=list)  # value=SBP, value2=DBP

    def latest_bp(self) -> SeriesPoint | None:
        return self.bp[-1] if self.bp else None


_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
_BP = re.compile(r"(\d{2,3})\s*/\s*(\d{2,3})")


_TOKEN = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_GROUPED = re.compile(r"-?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?")


def parse_number(text: str | None) -> float | None:
    """First number in a printed value ("13.2 H" -> 13.2, "<0.5" -> 0.5).
    Commas are thousands separators when they group digits the Indian or
    Western way ("1,50,000", "12,000", "1,234.5") and a decimal comma
    otherwise ("5,6")."""
    if not text:
        return None
    m = _TOKEN.search(text)
    if not m:
        return None
    token = m.group().rstrip(",")
    if _GROUPED.fullmatch(token):
        token = token.replace(",", "")
    else:
        token = token.replace(",", ".")
    m = _NUM.search(token)
    return float(m.group()) if m else None


def parse_bp_value(text: str | None) -> tuple[float, float] | None:
    if not text:
        return None
    m = _BP.search(text)
    if not m:
        return None
    sys_v, dia_v = float(m.group(1)), float(m.group(2))
    return (sys_v, dia_v) if sys_v > dia_v else None


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                 "%d %b %Y", "%d-%b-%Y", "%b %d, %Y", "%d %B %Y")


def parse_report_date(raw: str | None, fallback: datetime) -> datetime:
    """The printed report date when it parses, else the upload time."""
    if raw:
        cleaned = raw.strip()[:20]
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(cleaned, fmt).replace(
                    tzinfo=timezone.utc)
            except ValueError:
                continue
    return fallback


def classify_item(name: str, kind: str) -> str | None:
    """Which prediction series (if any) an extracted item feeds."""
    n = name.lower()
    if "urine" in n:
        return None
    if "hba1c" in n or "glycated" in n or "glycosylated" in n:
        return "hba1c"
    if "glucose" in n or "sugar" in n:
        if any(w in n for w in ("post", "pp", "random", "gtt", "tolerance")):
            return None  # non-fasting draws are not one comparable series
        return "glucose_fasting"
    if "cholesterol" in n and not any(
            w in n for w in ("hdl", "ldl", "vldl", "non", "ratio")):
        return "total_chol"
    if kind == "vital" and ("pressure" in n or n.strip() in ("bp", "b.p.")):
        return "bp"
    return None


def _to_mgdl(value: float, unit: str | None, per_mmol: float) -> float:
    if unit and "mmol" in unit.lower():
        return value * per_mmol
    return value


def _add_item(inputs: PredictionInputs, item: ReviewedValue,
              at: datetime) -> None:
    series = classify_item(item.name, item.kind)
    if series is None:
        return
    # imported here: app.plausibility reads this module's parsers
    from ..plausibility import check_value
    check = check_value(item)
    if check is not None and check.problem == "impossible":
        return   # kept as printed, but never a basis for a precaution
    if series == "bp":
        pair = parse_bp_value(item.value)
        if pair:
            inputs.bp.append(SeriesPoint(at=at, value=pair[0], value2=pair[1],
                                         source="report"))
        return
    value = parse_number(item.value)
    if value is None:
        return
    ref_low = parse_number(item.ref_low)
    ref_high = parse_number(item.ref_high)
    if check is not None:   # range_reversed: the printed range is unusable
        ref_low = ref_high = None
    if series in ("glucose_fasting", "total_chol"):
        per_mmol = (GLUCOSE_MGDL_PER_MMOL if series == "glucose_fasting"
                    else CHOL_MGDL_PER_MMOL)
        value = _to_mgdl(value, item.unit, per_mmol)
        if ref_low is not None:
            ref_low = _to_mgdl(ref_low, item.unit, per_mmol)
        if ref_high is not None:
            ref_high = _to_mgdl(ref_high, item.unit, per_mmol)
    getattr(inputs, series).append(SeriesPoint(
        at=at, value=value, ref_low=ref_low, ref_high=ref_high,
        source="report"))


async def gather_inputs(session: AsyncSession, user_id: str) -> PredictionInputs:
    inputs = PredictionInputs()
    inputs.profile = await session.get(HealthProfile, user_id)

    # newest valid extraction per page, across every report the user owns
    extractions = list(await session.scalars(
        select(Extraction)
        .join(Page, Extraction.page_id == Page.id)
        .join(Report, Page.report_id == Report.id)
        .where(Report.user_id == user_id, Report.is_deleted.is_(False), Extraction.is_valid.is_(True))
        .order_by(Extraction.page_id, Extraction.created_at.desc())
        .distinct(Extraction.page_id)
        .options(selectinload(Extraction.items),
                 joinedload(Extraction.page).joinedload(Page.report))))
    reviews = await latest_reviews(
        session, [i.id for e in extractions for i in e.items])
    for e in extractions:
        raw_date = ((e.payload or {}).get("page") or {}).get("report_date")
        at = parse_report_date(raw_date, e.page.report.created_at)
        for item in e.items:
            checked = effective(item, reviews.get(item.id))
            if checked.status in TRUSTED:
                _add_item(inputs, checked, at)

    vitals = await session.scalars(
        select(VitalLog).where(VitalLog.user_id == user_id)
        .order_by(VitalLog.measured_at))
    from ..plausibility import check_vital
    for v in vitals:
        # POST /vitals refuses these; rows from before that rule are skipped
        if check_vital(v.kind, v.value, v.value2, v.unit) is not None:
            continue
        if v.kind == "bp":
            inputs.bp.append(SeriesPoint(at=v.measured_at, value=v.value,
                                         value2=v.value2, source="vital"))
        elif v.kind == "glucose":
            inputs.glucose_fasting.append(SeriesPoint(
                at=v.measured_at,
                value=_to_mgdl(v.value, v.unit, GLUCOSE_MGDL_PER_MMOL),
                source="vital"))

    for series in (inputs.glucose_fasting, inputs.hba1c,
                   inputs.total_chol, inputs.bp):
        series.sort(key=lambda p: p.at)
    return inputs
