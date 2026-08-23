"""Async engine + session factory.

Neon realities encoded here, not scattered around the app:
- pool_pre_ping + pool_recycle: Neon scales to zero and kills idle
  connections; a stale pooled connection must cost a ping, not a 500.
- prepare_threshold=None on pooled endpoints: PgBouncer transaction mode
  breaks server-side prepared statements.
"""

import logging
import socket
from collections.abc import AsyncGenerator
from urllib.parse import urlsplit

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (AsyncSession, async_sessionmaker,
                                    create_async_engine)

from .config import get_settings

log = logging.getLogger(__name__)
_settings = get_settings()

engine = create_async_engine(
    _settings.database_url,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"prepare_threshold": None} if _settings.is_pooled else {},
)

if _settings.db_prefer_ipv4:
    _host = urlsplit(_settings.database_url).hostname or ""

    @event.listens_for(engine.sync_engine, "do_connect")
    def _prefer_ipv4(dialect, conn_rec, cargs, cparams):
        """Pin each new connection to the host's A record (see
        Settings.db_prefer_ipv4). Resolved per connect so an IP change
        never strands the pool; resolution failure falls back to libpq's
        own behaviour instead of failing the connect."""
        try:
            infos = socket.getaddrinfo(_host, 5432, socket.AF_INET,
                                       socket.SOCK_STREAM)
        except socket.gaierror as e:
            log.warning("ipv4 lookup for %s failed (%s); using default", _host, e)
            return None
        if infos:
            cparams["hostaddr"] = infos[0][4][0]
        return None

SessionLocal = async_sessionmaker(engine, class_=AsyncSession,
                                  expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: one session per request."""
    async with SessionLocal() as session:
        yield session
