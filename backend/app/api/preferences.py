"""Per-user preferences: the interface language and the consent answer.

The frontend asks for the language right after login when GET /preferences
has none, and stores the choice here so it follows the account to every
device (the locale cookie is only the per-browser copy). The consent
notice (app/consent.py) follows the same pattern one screen later: due
whenever the answered version is not the current one."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_user_id
from ..consent import CONSENT_VERSION, is_given
from ..db import get_read_session, get_session
from ..models import UserPreference
from ..schemas import ConsentIn, ConsentOut, PreferencesIn, PreferencesOut

router = APIRouter(tags=["preferences"])


def _out(pref: UserPreference | None) -> PreferencesOut:
    return PreferencesOut(
        locale=pref.locale if pref else None,
        consent=ConsentOut(
            version=pref.consent_version if pref else None,
            given=is_given(pref),
            current=CONSENT_VERSION,
            answered_at=pref.consented_at if pref else None))


async def _get_or_create(session: AsyncSession, user_id: str) -> UserPreference:
    pref = await session.get(UserPreference, user_id)
    if pref is None:
        pref = UserPreference(user_id=user_id)
        session.add(pref)
    return pref


@router.get("/preferences", response_model=PreferencesOut)
async def get_preferences(
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> PreferencesOut:
    return _out(await session.get(UserPreference, user_id))


@router.post("/preferences", response_model=PreferencesOut)
async def save_preferences(
    body: PreferencesIn,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> PreferencesOut:
    pref = await _get_or_create(session, user_id)
    pref.locale = body.locale
    await session.commit()
    return _out(pref)


@router.post("/preferences/consent", response_model=PreferencesOut)
async def answer_consent(
    body: ConsentIn,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> PreferencesOut:
    """Record the answer to the notice the user actually saw. A stale
    screen (an older version) is refused so an outdated notice can never
    count as consent to the current one. `given: false` is a real answer:
    withdrawing consent, or declining on the first screen."""
    if body.version != CONSENT_VERSION:
        raise HTTPException(409, f"the consent notice has changed (current "
                                 f"version {CONSENT_VERSION!r}); reload it")
    pref = await _get_or_create(session, user_id)
    pref.consent_version = body.version
    pref.consent_given = body.given
    pref.consented_at = datetime.now(timezone.utc)
    await session.commit()
    return _out(pref)
