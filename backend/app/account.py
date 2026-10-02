"""Account-deletion requests: the user asks, the owner erases by hand.

The consent notice (consent-v2) tells users that deleting a report hides it
and that erasing everything is a request to us. This module is that
request: a row in deletion_requests (the record that counts) and an email
to the owner (OWNER_EMAIL) through Resend, so it is not missed.

The mail is a side effect, never the source of truth: it goes after the
row is committed, and a failure only leaves notified_status behind status,
which the recovery sweep keeps retrying (MAX_NOTIFY_ATTEMPTS). Withdrawing
an open request mails the owner too - unless the first mail never went, in
which case there is nothing to take back.
"""

import asyncio
import logging
from datetime import timedelta

import httpx
from sqlalchemy import func, or_, and_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import SessionLocal
from .models import DeletionRequest

log = logging.getLogger(__name__)

REASONS = ("privacy", "not_useful", "hard_to_use", "other_app", "other")
REASON_TEXT = {
    "privacy": "Worried about privacy",
    "not_useful": "The app is not useful to me",
    "hard_to_use": "The app is hard to use",
    "other_app": "Moving to another app or service",
    "other": "Another reason",
}
MAX_NOTIFY_ATTEMPTS = 8
DAILY_LIMIT = 3          # requests a user can create in 24 h (withdraw/redo)

_tasks: set[asyncio.Task] = set()


async def account_contact(session: AsyncSession, user_id: str) -> tuple[str | None, str | None]:
    """(email, name) from Neon Auth's own user table, or (None, None) when
    there is none (AUTH_MODE=header dev users) or the schema is unreadable."""
    try:
        row = (await session.execute(
            text('select email, name from neon_auth."user" where id::text = :id'),
            {"id": user_id})).first()
    except Exception:
        log.warning("account: could not read neon_auth user %s", user_id)
        await session.rollback()
        return None, None
    return (row.email, row.name) if row else (None, None)


async def created_today(session: AsyncSession, user_id: str) -> int:
    return await session.scalar(
        select(func.count()).select_from(DeletionRequest).where(
            DeletionRequest.user_id == user_id,
            DeletionRequest.created_at > func.now() - timedelta(days=1))) or 0


def _needs_notice():
    return and_(
        DeletionRequest.notify_attempts < MAX_NOTIFY_ATTEMPTS,
        or_(and_(DeletionRequest.status == "open",
                 DeletionRequest.notified_status.is_(None)),
            and_(DeletionRequest.status == "withdrawn",
                 DeletionRequest.notified_status == "open")))


def _message(req: DeletionRequest) -> dict:
    who = req.email or "(no email on the account)"
    if req.status == "withdrawn":
        subject = f"Sehat Sathi: deletion request WITHDRAWN - {who}"
        body = (f"The user withdrew their account-deletion request.\n"
                f"Do not erase this account.\n\n")
    else:
        subject = f"Sehat Sathi: account deletion request - {who}"
        body = "A user asked for their account and all their data to be erased.\n\n"
    body += (f"Account email: {who}\n"
             f"User id: {req.user_id}\n"
             f"Request id: {req.id}\n"
             f"Asked on: {req.created_at:%Y-%m-%d %H:%M} UTC\n"
             f"Reason: {REASON_TEXT.get(req.reason, req.reason)}\n"
             f"Their note: {req.note or '-'}\n")
    s = get_settings()
    msg = {"from": s.mail_from, "to": [s.owner_email], "subject": subject,
           "text": body}
    if req.email:
        msg["reply_to"] = req.email
    return msg


async def _send(msg: dict) -> str | None:
    """POST to Resend; None on success, else a short error."""
    s = get_settings()
    if not s.resend_api_key or not s.owner_email:
        return "mail not configured (RESEND_API_KEY / OWNER_EMAIL)"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(s.resend_url, json=msg, headers={
                "Authorization": f"Bearer {s.resend_api_key}"})
    except httpx.HTTPError as e:
        return f"network: {e.__class__.__name__}"
    if r.status_code >= 300:
        return f"HTTP {r.status_code}: {r.text[:300]}"
    return None


async def notify_pending(request_id=None) -> int:
    """Mail the owner about every request whose status they have not been
    told yet (or just one). Returns how many mails went out. Unconfigured
    mail is not an attempt: the requests wait, unspent, for a key."""
    s = get_settings()
    if not s.resend_api_key or not s.owner_email:
        return 0
    sent = 0
    async with SessionLocal() as session:
        stmt = select(DeletionRequest).where(_needs_notice())
        if request_id is not None:
            stmt = stmt.where(DeletionRequest.id == request_id)
        for req in list(await session.scalars(stmt.with_for_update(skip_locked=True))):
            status = req.status
            error = await _send(_message(req))
            req.notify_attempts += 1
            req.notify_error = error
            if error is None:
                req.notified_status = status
                sent += 1
            else:
                log.warning("account: deletion mail for %s not sent: %s",
                            req.id, error)
        await session.commit()
    return sent


def notify_soon(request_id) -> None:
    """Fire-and-forget mail after the request's row is committed."""
    async def run():
        try:
            await notify_pending(request_id)
        except Exception:
            log.exception("account: deletion mail for %s failed", request_id)
    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
