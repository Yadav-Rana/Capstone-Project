"""Async engine + session factory.

Neon realities encoded here, not scattered around the app:
- pool_pre_ping + pool_recycle: Neon scales to zero and kills idle
  connections; a stale pooled connection must cost a ping, not a 500.
- prepare_threshold=None on pooled endpoints: PgBouncer transaction mode
  breaks server-side prepared statements.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (AsyncSession, async_sessionmaker,
                                    create_async_engine)

from .config import get_settings

_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"prepare_threshold": None} if _settings.is_pooled else {},
)

SessionLocal = async_sessionmaker(engine, class_=AsyncSession,
                                  expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: one session per request."""
    async with SessionLocal() as session:
        yield session
