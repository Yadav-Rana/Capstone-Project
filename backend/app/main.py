"""Sehat Sathi API entrypoint.

Run (from backend/):
    uv run uvicorn app.main:app --reload
"""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import recovery
from .api.account import router as account_router
from .api.glossary import router as glossary_router
from .api.predictions import router as predictions_router
from .api.preferences import router as preferences_router
from .api.trends import router as trends_router
from .api.reports import router as reports_router
from .api.vitals import router as vitals_router
from .config import get_settings
from .db import engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    if settings.app_env == "prod" and settings.auth_mode == "header":
        raise RuntimeError("AUTH_MODE=header is a local dev convenience; "
                           "prod must verify Neon Auth JWTs (AUTH_MODE=jwt)")
    if (settings.app_env == "prod"
            and settings.stale_after_s <= recovery.ENGINE_CALL_TIMEOUT_S):
        raise RuntimeError(
            f"STALE_AFTER_S={settings.stale_after_s} must exceed the engine "
            f"call timeout ({recovery.ENGINE_CALL_TIMEOUT_S}s) or the sweep "
            "could release a page mid-call")
    settings.auth_url  # fail fast if the auth URL cannot be derived
    sweeper = asyncio.create_task(recovery.periodic_sweep())
    yield
    sweeper.cancel()
    with suppress(asyncio.CancelledError):
        await sweeper
    await engine.dispose()


app = FastAPI(
    title="Sehat Sathi API",
    version="0.1.0",
    description="Health-literacy and record-keeping backend - built against "
                "the vlm extraction contract.",
    lifespan=lifespan,
)

# the browser calls the API directly with a bearer token (no cookies), so
# a plain allow-list of origins is enough; credentials stay off
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)

app.include_router(reports_router)
app.include_router(predictions_router)
app.include_router(vitals_router)
app.include_router(preferences_router)
app.include_router(trends_router)
app.include_router(glossary_router)
app.include_router(account_router)


@app.get("/health")
async def health() -> dict:
    """Liveness + a real DB round-trip (Neon may need a cold-start moment)."""
    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
    s = get_settings()
    return {"status": "ok", "env": s.app_env, "auth": s.auth_mode}
