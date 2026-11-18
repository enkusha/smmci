# app/ingestion/retry.py
"""
Retry and failure handling for ingestion jobs.

Strategy:
  - Quota exceeded:   No retry — quota resets at midnight Pacific.
                      Next retry scheduled for tomorrow 00:05 PT.
  - Rate limited:     Exponential backoff: 30s → 2m → 8m → 32m (capped at 1h)
  - Network errors:   Exponential backoff: same as rate limited
  - API errors (4xx): No retry for 403/404.  Retry once for 5xx.
  - Internal errors:  Retry up to max_attempts with exponential backoff.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from app.ingestion.youtube_client import (
    QuotaExceededError,
    RateLimitError,
    YouTubeAPIError,
    YouTubeErrorCode,
)
from app.models.ingestion_models import IngestionResult

logger = logging.getLogger(__name__)

# Backoff schedule (seconds) per attempt number
BACKOFF_SCHEDULE: dict[int, int] = {
    1: 30,         # 30 seconds
    2: 120,        # 2 minutes
    3: 480,        # 8 minutes
    4: 1_800,      # 30 minutes
    5: 3_600,      # 1 hour
}
MAX_ATTEMPTS = 3

# Non-retryable error codes
NO_RETRY_CODES = {
    YouTubeErrorCode.QUOTA_EXCEEDED,   # Handled separately — retry tomorrow
    YouTubeErrorCode.FORBIDDEN,
    YouTubeErrorCode.NOT_FOUND,
    YouTubeErrorCode.COMMENTS_DISABLED,
}


def _next_midnight_pacific() -> datetime:
    """
    Return the next midnight Pacific Time (UTC-8 / UTC-7 DST).
    We use a fixed UTC-8 offset here; for full DST handling, use pytz or zoneinfo.
    YouTube quota resets at midnight US/Pacific.
    """
    pacific_offset = timedelta(hours=8)   # UTC-8 (conservative — ignores DST)
    now_pacific = datetime.now(tz=timezone.utc) - pacific_offset
    # Next midnight Pacific = today at 00:00 + 1 day, then convert back to UTC
    next_midnight_pacific = (now_pacific.replace(
        hour=0, minute=5, second=0, microsecond=0
    ) + timedelta(days=1))
    return next_midnight_pacific + pacific_offset   # back to UTC


def compute_next_retry(
    result: IngestionResult,
    attempt: int,
    max_attempts: int = MAX_ATTEMPTS,
    job_type: str | None = None,
    target_id: str | None = None,
    source_id: str | None = None,
) -> datetime | None:
    """
    Given a failed IngestionResult and the current attempt number, return:
      - datetime: when to retry
      - None: do not retry (either success, non-retryable, or max_attempts exceeded)
    """
    if result.success:
        return None

    error_code_str = result.error_code or ""

    # Quota exhausted — retry after quota reset (next midnight Pacific)
    if error_code_str == YouTubeErrorCode.QUOTA_EXCEEDED.value:
        next_run = _next_midnight_pacific()
        ctx = f" job_type={job_type}" if job_type else ""
        ctx += f" target={target_id}" if target_id else ""
        ctx += f" source={source_id}" if source_id else ""
        logger.info(
            "[Retry] Quota exceeded%s — scheduling retry at %s",
            ctx,
            next_run.isoformat(),
        )
        return next_run

    # Non-retryable error codes
    for code in NO_RETRY_CODES:
        if error_code_str == code.value:
            ctx = f" job_type={job_type}" if job_type else ""
            ctx += f" target={target_id}" if target_id else ""
            ctx += f" source={source_id}" if source_id else ""
            logger.info(
                "[Retry] Non-retryable error code=%s%s — no retry",
                error_code_str,
                ctx,
            )
            return None

    # Max attempts exhausted
    if attempt >= max_attempts:
        ctx = f" job_type={job_type}" if job_type else ""
        ctx += f" target={target_id}" if target_id else ""
        ctx += f" source={source_id}" if source_id else ""
        logger.warning(
            "[Retry] Max attempts (%d) reached for error=%s%s — giving up",
            max_attempts, error_code_str, ctx,
        )
        return None

    # Exponential backoff
    wait_seconds = BACKOFF_SCHEDULE.get(attempt, 3_600)
    next_run = datetime.now(tz=timezone.utc) + timedelta(seconds=wait_seconds)
    ctx = f" job_type={job_type}" if job_type else ""
    ctx += f" target={target_id}" if target_id else ""
    ctx += f" source={source_id}" if source_id else ""
    logger.info(
        "[Retry] Scheduling retry attempt=%d in %ds at %s%s",
        attempt + 1, wait_seconds, next_run.isoformat(), ctx,
    )
    return next_run


async def run_pending_retries(user_id_lookup: dict | None = None) -> None:
    from app.ingestion.ingestion_repository import get_jobs_due_for_retry
    from app.ingestion.post_pipeline import run_post_ingestion
    from app.ingestion.comment_pipeline import run_comment_ingestion
    from app.models.ingestion_models import VideoIngestionConfig, CommentIngestionConfig
    from uuid import UUID

    user_id_lookup = user_id_lookup or {}

    due = await get_jobs_due_for_retry()
    if not due:
        logger.debug("[Retry] No jobs due for retry")
        return

    logger.info("[Retry] Processing %d retryable jobs", len(due))

    for job in due:
        source_id = UUID(str(job["source_id"]))
        user_id = user_id_lookup.get(str(source_id))
        attempt = job["attempt_number"] + 1
        max_attempts = job["max_attempts"]
        reason = job.get("error_code") or job.get("error_message")

        if job["job_type"] == "channel_videos":
            config = VideoIngestionConfig(
                source_id=source_id,
                channel_id=job["target_id"],
            )
            logger.info(
                "[Retry] Retrying channel_videos source=%s channel=%s attempt=%d/%d — reason=%s",
                source_id, job["target_id"], attempt, max_attempts, reason,
            )
            await run_post_ingestion(config, user_id=None)

        elif job["job_type"] == "video_comments":
            from app.db.pool import fetchrow as db_fetchrow

            aj = await db_fetchrow(
                """
                SELECT id FROM analysis_jobs
                WHERE source_id = $1 AND target_id = $2
                ORDER BY created_at DESC LIMIT 1
                """,
                source_id,
                job["target_id"],
            )
            if not aj:
                logger.warning("[Retry] No analysis_job for video=%s — skipping", job["target_id"])
                continue

            config = CommentIngestionConfig(
                source_id=source_id,
                job_id=aj["id"],
                video_id=job["target_id"],
            )
            logger.info(
                "[Retry] Retrying video_comments source=%s video=%s attempt=%d/%d — reason=%s",
                source_id, job["target_id"], attempt, max_attempts, reason,
            )
            await run_comment_ingestion(config, user_id=None)