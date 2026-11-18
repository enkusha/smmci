from __future__ import annotations

import asyncio
import logging
import os
import sys
from uuid import UUID

from app.config import settings
from app.db.pool import execute, fetch, fetchrow

logger = logging.getLogger(__name__)


async def cleanup_stale_analysis_runs() -> None:
    stale_after = max(1, settings.analysis_worker_stale_after_minutes)
    try:
        result = await execute(
            """
            UPDATE analysis_worker_runs
            SET status = 'failed',
                error_message = 'Worker heartbeat timed out; queued for retry by scheduler.',
                completed_at = NOW()
            WHERE status = 'running'
              AND updated_at < NOW() - ($1 * INTERVAL '1 minute')
            """,
            stale_after,
        )
    except RuntimeError as exc:
        if "Database pool is not initialised" in str(exc):
            logger.debug("[AnalysisWorker] Skipping stale cleanup before DB pool init")
            return
        raise
    if result and not result.endswith(" 0"):
        logger.warning("[AnalysisWorker] Cleaned up stale run(s): %s", result)


async def queue_analysis_run_for_workspace(
    workspace_id: UUID,
    workspace_name: str | None = None,
) -> tuple[UUID, str]:
    """Create or reuse a queued/running analysis run for a workspace."""
    await cleanup_stale_analysis_runs()

    existing = await fetchrow(
        """
        SELECT id, status
        FROM analysis_worker_runs
        WHERE workspace_id = $1
          AND status IN ('queued', 'running')
        ORDER BY created_at ASC
        LIMIT 1
        """,
        workspace_id,
    )
    if existing:
        return existing["id"], existing["status"]

    if workspace_name is None:
        workspace = await fetchrow("SELECT name FROM workspaces WHERE id = $1", workspace_id)
        workspace_name = workspace["name"] if workspace else None

    row = await fetchrow(
        """
        INSERT INTO analysis_worker_runs (
            workspace_id,
            workspace_name,
            status
        )
        VALUES ($1, $2, 'queued')
        RETURNING id
        """,
        workspace_id,
        workspace_name,
    )
    return row["id"], "queued"


async def queue_analysis_run_for_source(source_id: UUID) -> tuple[UUID, str, UUID] | None:
    source = await fetchrow(
        """
        SELECT s.workspace_id, w.name AS workspace_name
        FROM sources s
        JOIN workspaces w ON w.id = s.workspace_id
        WHERE s.id = $1
        """,
        source_id,
    )
    if not source:
        return None
    run_id, run_status = await queue_analysis_run_for_workspace(
        source["workspace_id"],
        source["workspace_name"],
    )
    return run_id, run_status, source["workspace_id"]


async def get_workspaces_with_pending_analysis(limit: int = 10) -> list[dict]:
    await cleanup_stale_analysis_runs()

    rows = await fetch(
        """
        SELECT
            w.id AS workspace_id,
            w.name AS workspace_name,
            COUNT(yc.id) AS pending_comments,
            MAX(awr_history.created_at) AS last_analysis_run_at
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN sources s ON s.id = aj.source_id
        JOIN workspaces w ON w.id = s.workspace_id
        LEFT JOIN analysis_worker_runs awr_history ON awr_history.workspace_id = w.id
        WHERE w.is_active = TRUE
          AND (
              yc.text_cleaned IS NULL
              OR yc.topics IS NULL
              OR yc.sentiment_label IS NULL
              OR yc.aspect_analysis_completed_at IS NULL
              OR EXISTS (
                  SELECT 1
                  FROM aspects a
                  WHERE a.workspace_id = w.id
                    AND a.is_active = TRUE
                    AND a.updated_at > yc.aspect_analysis_completed_at
              )
          )
          AND NOT EXISTS (
              SELECT 1
              FROM analysis_worker_runs awr
              WHERE awr.workspace_id = w.id
                AND awr.status IN ('queued', 'running')
          )
        GROUP BY w.id, w.name
        ORDER BY
            MAX(awr_history.created_at) ASC NULLS FIRST,
            MIN(yc.created_at) ASC
        LIMIT $1
        """,
        limit,
    )
    return [dict(row) for row in rows]


async def launch_analysis_worker_once(workspace_id: UUID, run_id: UUID) -> None:
    """Launch a one-shot analysis worker in a separate subprocess."""
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.workers.analysis_worker",
        "--once",
        "--workspace-id",
        str(workspace_id),
        "--run-id",
        str(run_id),
        "--batch-size",
        str(settings.analysis_worker_batch_size),
        "--max-batches",
        str(settings.analysis_worker_max_batches_per_run),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if stdout:
        logger.info("[AnalysisWorker] %s", stdout.decode(errors="replace").strip())
    if stderr:
        logger.warning("[AnalysisWorker] %s", stderr.decode(errors="replace").strip())
    if process.returncode != 0:
        logger.error(
            "[AnalysisWorker] exited with return code %s for workspace=%s run=%s",
            process.returncode,
            workspace_id,
            run_id,
        )


def launch_analysis_worker_background(workspace_id: UUID, run_id: UUID) -> None:
    # With ANALYSIS_AUTO_RUN_ENABLED=false the API runs without the AI libraries
    # (for example on a small free host); the queued run is then picked up by
    # an analysis worker running elsewhere against the same database.
    if not settings.analysis_auto_run_enabled:
        logger.info("[AnalysisWorker] Run %s queued for an external analysis worker", run_id)
        return
    asyncio.create_task(launch_analysis_worker_once(workspace_id, run_id))
