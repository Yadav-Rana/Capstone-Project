"""Per-user preferences - the interface language today.

The frontend asks for the language right after login when GET /preferences
has none, and stores the choice here so it follows the account to every
device (the locale cookie is only the per-browser copy)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user_id
from ..db import get_session
from ..models import UserPreference
from ..schemas import PreferencesIn, PreferencesOut

router = APIRouter(tags=["preferences"])


@router.get("/preferences", response_model=PreferencesOut)
async def get_preferences(
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> PreferencesOut:
    pref = await session.get(UserPreference, user_id)
    return PreferencesOut(locale=pref.locale if pref else None)


@router.post("/preferences", response_model=PreferencesOut)
async def save_preferences(
    body: PreferencesIn,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> PreferencesOut:
    pref = await session.get(UserPreference, user_id)
    if pref is None:
        pref = UserPreference(user_id=user_id)
        session.add(pref)
    pref.locale = body.locale
    await session.commit()
    return PreferencesOut(locale=pref.locale)
