# app/db/pool.py
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

import asyncpg
from asyncpg import Pool, Connection

from app.config import settings

logger = logging.getLogger(__name__)

_pool: Pool | None = None


# Retry delays (seconds) when the database cannot be reached at startup, e.g.
# while a paused managed database (Neon) is waking up.
_CONNECT_RETRY_DELAYS = (2, 5, 10, 20)


async def init_pool() -> None:
    """Create the asyncpg connection pool. Call once at startup."""
    global _pool
    for attempt, delay in enumerate((*_CONNECT_RETRY_DELAYS, None), start=1):
        try:
            _pool = await _create_pool()
            break
        except (OSError, asyncio.TimeoutError, asyncpg.exceptions.CannotConnectNowError,
                asyncpg.exceptions.ConnectionDoesNotExistError) as exc:
            if delay is None:
                raise
            logger.warning("[DB] Database not reachable (%s, attempt %d); retrying in %d s",
                           exc.__class__.__name__, attempt, delay)
            await asyncio.sleep(delay)
    logger.info("[DB] Connection pool initialised")


async def _create_pool() -> Pool:
    return await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=2,
        max_size=20,
        timeout=settings.database_connect_timeout_seconds,
        command_timeout=30,
        # Close connections idle for over a minute. Managed databases such as
        # Neon drop connections when they pause after a few idle minutes; without
        # this the pool would hand out a dead connection after such a pause.
        max_inactive_connection_lifetime=60,
        ssl="require" if settings.is_production else None,
    )


async def close_pool() -> None:
    """Gracefully close the pool. Call at shutdown."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        logger.info("[DB] Connection pool closed")


def get_pool() -> Pool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialised. Call init_pool() first.")
    return _pool


async def fetch(query: str, *args: Any) -> list[asyncpg.Record]:
    """Fetch multiple rows."""
    async with get_pool().acquire() as conn:
        return await conn.fetch(query, *args)


async def fetchrow(query: str, *args: Any) -> asyncpg.Record | None:
    """Fetch a single row."""
    async with get_pool().acquire() as conn:
        return await conn.fetchrow(query, *args)


async def execute(query: str, *args: Any) -> str:
    """Execute a statement (INSERT / UPDATE / DELETE)."""
    async with get_pool().acquire() as conn:
        return await conn.execute(query, *args)


@asynccontextmanager
async def transaction() -> AsyncGenerator[Connection, None]:
    """Async context manager that provides a connection inside a transaction."""
    async with get_pool().acquire() as conn:
        async with conn.transaction():
            yield conn
