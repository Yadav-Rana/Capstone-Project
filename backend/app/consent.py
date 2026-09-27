"""Consent to send data to outside AI services (PLAN.md section 11).

Two things leave the server today, and only these two: the MASKED image
of a scanned page goes to Google Gemini to be read (app/redact.py paints
the identifiers over first), and a voice clip goes to Bhashini for
transcription. Digital PDFs, explanations, trends and predictions never
leave. The consent screen names both, and this module is the single
place the API asks "may this user's data leave?".

The answer is stored on the account (user_preferences), versioned: the
screen is shown again whenever CONSENT_VERSION changes, because a changed
notice is a new question. "No" is an answer too - it is recorded at the
same version so the screen does not nag; the user can change it any time
from Profile. Without consent a scanned page simply stays pending (the
API says why with a 403), and voice falls back to the local model.

Enforced server-side, never only in the UI: the extraction worker and the
voice endpoint both check here, so a stale browser cannot send anything.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from .models import UserPreference

# Bump when the notice text changes in a way the user must see again.
# v2 (2026-09-27): says how deletion works - a deleted report is gone
# from the app; erasing everything is an account deletion request.
CONSENT_VERSION = "consent-v2"

# The services named on the notice - what the user is agreeing to.
EXTERNAL_SERVICES = ("gemini", "bhashini")


def is_current(pref: UserPreference | None) -> bool:
    """Has this user answered THIS version of the notice (yes or no)?"""
    return pref is not None and pref.consent_version == CONSENT_VERSION


def is_given(pref: UserPreference | None) -> bool:
    return is_current(pref) and bool(pref.consent_given)


async def has_consent(session: AsyncSession, user_id: str) -> bool:
    """May this user's data be sent to an outside service right now?"""
    return is_given(await session.get(UserPreference, user_id))
