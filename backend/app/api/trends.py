"""GET /trends - every checked lab value, grouped by LOINC code (app/trends.py)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .. import loinc
from ..auth import current_user_id
from ..db import get_read_session, get_session
from ..schemas import TrendPointOut, TrendSeriesOut, TrendsOut, UnmappedOut
from ..trends import build_trends

router = APIRouter(tags=["trends"])


@router.get("/trends", response_model=TrendsOut)
async def get_trends(
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> TrendsOut:
    t = await build_trends(session, user_id)
    return TrendsOut(
        series=[TrendSeriesOut(
            code=s.code, name=s.name, category=s.category, unit=s.unit,
            points=[TrendPointOut(at=p.at, value=p.value, ref_low=p.ref_low,
                                  ref_high=p.ref_high, report_id=p.report_id,
                                  flag=p.flag) for p in s.points])
            for s in t.series],
        unmapped=[UnmappedOut(name=n, count=c) for n, c in t.unmapped],
        unchecked=t.unchecked, skipped_units=t.skipped_units,
        skipped_unusual=t.skipped_unusual,
        mapping_version=loinc.VERSION)
