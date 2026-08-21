"""Sehat Sathi API entrypoint.

Run (from backend/):
    uv run uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from .api.reports import router as reports_router
from .config import get_settings
from .db import engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    if settings.app_env == "prod" and settings.auth_mode == "header":
        raise RuntimeError("AUTH_MODE=header is a local dev convenience; "
                           "prod must verify Neon Auth JWTs (AUTH_MODE=jwt)")
    settings.auth_url  # fail fast if the auth URL cannot be derived
    yield
    await engine.dispose()


app = FastAPI(
    title="Sehat Sathi API",
    version="0.1.0",
    description="Health-literacy and record-keeping backend - built against "
                "the vlm extraction contract.",
    lifespan=lifespan,
)

app.include_router(reports_router)


@app.get("/health")
async def health() -> dict:
    """Liveness + a real DB round-trip (Neon may need a cold-start moment)."""
    async with engine.connect() as conn:
        await conn.execute(text("select 1"))
    s = get_settings()
    return {"status": "ok", "env": s.app_env, "auth": s.auth_mode}
