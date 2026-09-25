"""Async engine + session factory.

Neon realities encoded here, not scattered around the app:
- pool_pre_ping + pool_recycle: Neon scales to zero and kills idle
  connections; a stale pooled connection must cost a ping, not a 500.
- prepare_threshold=None on pooled endpoints: PgBouncer transaction mode
  breaks server-side prepared statements.
"""

import logging
import socket
import time
from collections.abc import AsyncGenerator
from urllib.parse import urlsplit

from sqlalchemy import event, exc
from sqlalchemy.ext.asyncio import (AsyncSession, async_sessionmaker,
                                    create_async_engine)

from .config import get_settings

log = logging.getLogger(__name__)
_settings = get_settings()

# Neon is ~260 ms away per round trip (measured 2026-09-25 from the owner's
# network), so every statement counts: a GET used to cost 4 trips (ping,
# BEGIN, SELECT, ROLLBACK) = one full second before any work. Two cuts:
# - the pre-ping only runs for a connection idle longer than PING_AFTER_S
#   (Neon kills idle connections after minutes, not seconds), see below;
# - reads run on an AUTOCOMMIT view of the same pool (no BEGIN/ROLLBACK),
#   see get_read_session().
PING_AFTER_S = 20.0

engine = create_async_engine(
    _settings.database_url,
    pool_pre_ping=False,   # replaced by the idle-aware ping below
    pool_recycle=300,
    connect_args={"prepare_threshold": None} if _settings.is_pooled else {},
)

# same pool, autocommit isolation: one SELECT is one round trip
read_engine = engine.execution_options(isolation_level="AUTOCOMMIT")


@event.listens_for(engine.sync_engine, "checkin")
def _stamp_checkin(dbapi_conn, conn_rec):
    conn_rec.info["checked_in_at"] = time.monotonic()


@event.listens_for(engine.sync_engine, "checkout")
def _ping_if_idle(dbapi_conn, conn_rec, conn_proxy):
    """pool_pre_ping, but only when the connection sat idle long enough
    to be at risk - a connection used a second ago is not re-verified."""
    idle = time.monotonic() - conn_rec.info.get("checked_in_at", 0.0)
    if idle < PING_AFTER_S:
        return
    # the dialect's own ping (what pool_pre_ping calls): it knows how to
    # drive the async-adapted DBAPI connection from this sync hook
    try:
        alive = engine.dialect.do_ping(dbapi_conn)
    except Exception as e:  # stale: drop it and let the pool retry once
        raise exc.DisconnectionError() from e
    if not alive:
        raise exc.DisconnectionError()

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
ReadSession = async_sessionmaker(read_engine, class_=AsyncSession,
                                 expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: one transactional session per request (writes)."""
    async with SessionLocal() as session:
        yield session


async def get_read_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for GET endpoints: autocommit, so each SELECT is
    a single round trip with no BEGIN/ROLLBACK around it. Reads that need
    one snapshot across several statements should use get_session."""
    async with ReadSession() as session:
        yield session
