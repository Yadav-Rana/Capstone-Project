"""Asking for the whole account to be erased (app/account.py).

GET shows the open request (null when there is none), POST makes one -
or returns the one already open, so a double tap never makes two - and
DELETE withdraws it. Nothing here erases data: the owner does that by
hand after the email, and the request row is the record of the ask."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .. import account
from ..auth import current_user_id
from ..db import get_read_session, get_session
from ..models import DeletionRequest
from ..schemas import DeletionRequestIn, DeletionRequestOut

router = APIRouter(tags=["account"])


async def _open(session: AsyncSession, user_id: str) -> DeletionRequest | None:
    return await session.scalar(select(DeletionRequest).where(
        DeletionRequest.user_id == user_id, DeletionRequest.status == "open"))


@router.get("/account/deletion-request",
            response_model=DeletionRequestOut | None)
async def get_deletion_request(
    session: AsyncSession = Depends(get_read_session),
    user_id: str = Depends(current_user_id),
) -> DeletionRequest | None:
    return await _open(session, user_id)


@router.post("/account/deletion-request", response_model=DeletionRequestOut,
             status_code=201)
async def request_deletion(
    body: DeletionRequestIn,
    response: Response,
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> DeletionRequest:
    existing = await _open(session, user_id)
    if existing is not None:
        response.status_code = 200
        return existing
    if await account.created_today(session, user_id) >= account.DAILY_LIMIT:
        raise HTTPException(429, "too many deletion requests today; "
                                 "try again tomorrow")
    email, _ = await account.account_contact(session, user_id)
    note = (body.note or "").strip() or None
    req = DeletionRequest(user_id=user_id, email=email, reason=body.reason,
                          note=note)
    session.add(req)
    try:
        await session.commit()
    except IntegrityError:            # a parallel tap won the unique index
        await session.rollback()
        existing = await _open(session, user_id)
        if existing is None:
            raise
        response.status_code = 200
        return existing
    await session.refresh(req)
    account.notify_soon(req.id)
    return req


@router.delete("/account/deletion-request", status_code=204)
async def withdraw_deletion_request(
    session: AsyncSession = Depends(get_session),
    user_id: str = Depends(current_user_id),
) -> Response:
    req = await _open(session, user_id)
    if req is None:
        raise HTTPException(404, "no open deletion request")
    req.status = "withdrawn"
    await session.commit()
    account.notify_soon(req.id)
    return Response(status_code=204)
