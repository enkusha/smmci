"""The analysis worker survives a lost database connection (e.g. Neon pausing)."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import asyncpg

from app.workers import analysis_worker


def test_lost_connection_while_polling_is_not_fatal():
    err = asyncpg.exceptions.ConnectionDoesNotExistError("connection was closed in the middle of operation")
    with patch.object(analysis_worker, "_claim_next_queued_run", AsyncMock(side_effect=err)):
        assert asyncio.run(analysis_worker._claim_next_queued_run_safely()) is None


def test_queued_run_is_returned_when_connection_is_fine():
    run = {"id": "r1", "workspace_id": "w1", "workspace_name": "W"}
    with patch.object(analysis_worker, "_claim_next_queued_run", AsyncMock(return_value=run)):
        assert asyncio.run(analysis_worker._claim_next_queued_run_safely()) == run


def test_other_errors_are_not_hidden():
    with patch.object(analysis_worker, "_claim_next_queued_run", AsyncMock(side_effect=ValueError("bug"))):
        try:
            asyncio.run(analysis_worker._claim_next_queued_run_safely())
        except ValueError:
            return
    raise AssertionError("ValueError should propagate")


def test_pool_start_retries_while_database_wakes_up():
    from app.db import pool

    fake_pool = object()
    create = AsyncMock(side_effect=[TimeoutError(), TimeoutError(), fake_pool])
    with patch.object(pool, "_create_pool", create), patch.object(pool.asyncio, "sleep", AsyncMock()) as sleep:
        asyncio.run(pool.init_pool())
    assert pool._pool is fake_pool and create.await_count == 3 and sleep.await_count == 2
    pool._pool = None


def test_pool_start_gives_up_after_the_last_retry():
    from app.db import pool

    create = AsyncMock(side_effect=TimeoutError())
    with patch.object(pool, "_create_pool", create), patch.object(pool.asyncio, "sleep", AsyncMock()):
        try:
            asyncio.run(pool.init_pool())
        except TimeoutError:
            assert create.await_count == len(pool._CONNECT_RETRY_DELAYS) + 1
            return
    raise AssertionError("TimeoutError should propagate after the retries")
