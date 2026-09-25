"""Prediction & precaution endpoints (PLAN.md section 7).

GET /predictions recomputes on demand from whatever the user has
accumulated and appends a risk_assessments audit row whenever the result
actually changed - append-only, like extraction lineage. The response
carries bands and drivers only; scores and probabilities live in the audit
rows and are never serialized.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user_id
from ..db import get_read_session, get_session
from ..models import HealthProfile, RiskAssessment
from ..predictions.engine import Assessment, get_prediction_engine
from ..predictions.values import gather_inputs
from ..schemas import PredictionOut, ProfileIn, ProfileOut

router = APIRouter(tags=["predictions"])


@router.get("/profile", response_model=ProfileOut)
async def get_profile(
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> ProfileOut:
    profile = await session.get(HealthProfile, user_id)
    if profile is None:
        return ProfileOut()  # an empty profile, not a 404 - it is optional
    return ProfileOut.model_validate(profile)


@router.post("/profile", response_model=ProfileOut)
async def upsert_profile(
    body: ProfileIn,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> ProfileOut:
    profile = await session.get(HealthProfile, user_id)
    if profile is None:
        profile = HealthProfile(user_id=user_id)
        session.add(profile)
    for field, value in body.model_dump().items():
        setattr(profile, field, value)
    await session.commit()
    await session.refresh(profile)
    return ProfileOut.model_validate(profile)


def _changed(stored: RiskAssessment | None, a: Assessment) -> bool:
    if stored is None:
        return True
    return (stored.band != a.band or stored.status != a.status
            or stored.inputs != a.inputs or stored.model_id != a.model_id)


@router.get("/predictions", response_model=list[PredictionOut])
async def get_predictions(
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> list[PredictionOut]:
    engine = get_prediction_engine()
    inputs = await gather_inputs(session, user_id)
    # the latest stored row per condition in ONE query (Neon is ~260 ms
    # away per round trip; one lookup per condition was three)
    latest = {row.condition: row for row in await session.scalars(
        select(RiskAssessment)
        .where(RiskAssessment.user_id == user_id)
        .order_by(RiskAssessment.condition, RiskAssessment.created_at.desc())
        .distinct(RiskAssessment.condition))}
    out: list[PredictionOut] = []
    for a in engine.assess(inputs):
        stored = latest.get(a.condition)
        if _changed(stored, a):
            stored = RiskAssessment(
                user_id=user_id, condition=a.condition, engine=engine.name,
                model_id=a.model_id, model_version=a.model_version,
                status=a.status, band=a.band, inputs=a.inputs,
                detail={**a.detail, "drivers": a.drivers,
                        "missing": a.missing})
            session.add(stored)
            await session.commit()
            await session.refresh(stored)
        out.append(PredictionOut(
            condition=a.condition, status=a.status, band=a.band,
            model_id=a.model_id, model_version=a.model_version,
            drivers=a.drivers, missing=a.missing,
            computed_at=stored.created_at))
    return out
