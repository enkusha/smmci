# app/scheduler/scheduler.py
"""
Background ingestion scheduler.

Jobs:
  - ingest_due_sources      every 10 min — pick up any source whose next_ingest_at has passed
  - process_retries         every 5  min — re-run backed-off failed jobs
  - refresh_expiring_tokens every 30 min — proactive OAuth token refresh
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.config import settings
from app.db.pool import fetch
from app.ingestion.comment_pipeline import run_comment_ingestion
from app.ingestion.post_pipeline import run_post_ingestion, run_single_video_ingestion
from app.ingestion.retry import run_pending_retries
from app.models.ingestion_models import VideoIngestionConfig, CommentIngestionConfig
from app.services.workspace_repository import (
    get_sources_due_for_ingestion,
    mark_source_ingested,
    get_aspects_for_workspace,
    set_source_run_state,
)
from app.services.analysis_run_repository import (
    get_workspaces_with_pending_analysis,
    launch_analysis_worker_background,
    queue_analysis_run_for_workspace,
)
from app.services.token_refresh import refresh_expiring_tokens

logger = logging.getLogger(__name__)
_scheduler: AsyncIOScheduler | None = None


# ── Job: ingest all sources that are due ──────────────────────────────────────

async def run_source_ingestion(source: dict) -> None:
    source_id: UUID = source["id"]
    channel_id: str | None = source.get("platform_channel_id")
    workspace_id: UUID = source["workspace_id"]
    platform: str = source.get("platform", "youtube")

    if not channel_id:
        logger.warning("[Scheduler] Source %s has no resolved channel_id — skipping", source_id)
        await set_source_run_state(source_id, "failed", "The source has not been validated yet.")
        return

    if platform != "youtube":
        logger.info("[Scheduler] Platform %s not yet supported — skipping source %s", platform, source_id)
        await set_source_run_state(source_id, "failed", f"Platform {platform} is not supported yet.")
        return

    run_warning: str | None = None
    try:
        await set_source_run_state(source_id, "collecting")
        logger.info("[Scheduler] Ingesting source=%s channel=%s", source_id, channel_id)

        if source.get("source_type") == "video" and source.get("platform_video_id"):
            # Single-video source: refresh just that video (no channel listing).
            post_result = await run_single_video_ingestion(source_id, source["platform_video_id"])
        else:
            post_config = VideoIngestionConfig(
                source_id=source_id,
                channel_id=channel_id,
                max_videos=source.get("max_videos_per_run", 5),
                max_videos_total=source.get("max_videos_total"),
                fetch_stats=True,
            )
            post_result = await run_post_ingestion(post_config, user_id=None)

        logger.info(
            "[Scheduler] source=%s posts: fetched=%d saved=%d quota=%d",
            source_id,
            post_result.items_fetched,
            post_result.items_saved,
            post_result.quota_units_used,
        )
        if not post_result.success:
            run_warning = f"Fetching videos failed: {post_result.error_message or post_result.error_code}"

        from app.db.pool import fetchrow
        from app.ingestion.ingestion_repository import get_posts_pending_comment_ingestion

        pending_posts = await get_posts_pending_comment_ingestion(
            source_id=source_id,
            limit=10,
        )

        await get_aspects_for_workspace(workspace_id, active_only=True)

        for post in pending_posts:
            try:
                existing_job = await fetchrow(
                    """
                    SELECT id FROM analysis_jobs
                    WHERE source_id = $1 AND target_id = $2
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    source_id,
                    post["platform_post_id"],
                )
            except Exception as exc:
                logger.exception(
                    "[Scheduler] Failed to SELECT analysis_job for source=%s video=%s: %s",
                    source_id,
                    post["platform_post_id"],
                    exc,
                )
                existing_job = None

            if existing_job:
                job_id = existing_job["id"]
            else:
                try:
                    ws_row = await fetchrow(
                        "SELECT owner_id FROM workspaces WHERE id = $1",
                        workspace_id,
                    )
                    new_job = await fetchrow(
                        """
                        INSERT INTO analysis_jobs
                            (user_id, source_id, target_type, target_id, status)
                        VALUES ($1, $2, 'video', $3, 'running')
                        RETURNING id
                        """,
                        ws_row["owner_id"],
                        source_id,
                        post["platform_post_id"],
                    )
                    job_id = new_job["id"]
                except Exception as exc:
                    logger.exception(
                        "[Scheduler] Failed to INSERT analysis_job for source=%s video=%s: %s",
                        source_id,
                        post["platform_post_id"],
                        exc,
                    )
                    continue

            comment_config = CommentIngestionConfig(
                source_id=source_id,
                job_id=job_id,
                video_id=post["platform_post_id"],
                post_id=post["id"],
                max_comments=source.get("max_comments_per_video", 50),
            )
            comment_result = await run_comment_ingestion(
                comment_config,
                user_id=None,
                post_id=post["id"],
            )
            logger.info(
                "[Scheduler] source=%s video=%s comments: fetched=%d saved=%d",
                source_id,
                post["platform_post_id"],
                comment_result.items_fetched,
                comment_result.items_saved,
            )

            if settings.scheduler_run_analysis:
                try:
                    from app.ingestion.multimodal_analysis_pipeline import run_multimodal_analysis
                    analysis_result = await run_multimodal_analysis(job_id, source_id)
                    logger.info(
                        "[Scheduler] source=%s multimodal analysis: comments=%d thumbnails=%d",
                        source_id,
                        analysis_result.comments.comments_analyzed,
                        analysis_result.thumbnails.posts_analyzed,
                    )
                except Exception as exc:
                    logger.warning(
                        "[Scheduler] Multimodal analysis failed for job=%s source=%s: %s",
                        job_id, source_id, exc,
                    )
            else:
                logger.info(
                    "[Scheduler] Multimodal analysis skipped for job=%s source=%s",
                    job_id,
                    source_id,
                )

        await mark_source_ingested(source_id, source.get("ingest_interval_hours", 24))
        await set_source_run_state(source_id, "idle", run_warning)

    except Exception as exc:
        logger.exception("[Scheduler] Ingestion failed for source=%s: %s", source_id, exc)
        await set_source_run_state(source_id, "failed", f"Collection stopped with an error: {exc}")


async def job_ingest_due_sources() -> None:
    """
    Global sweep: find every active source whose next_ingest_at <= NOW()
    across all workspaces and run the post + comment ingestion pipeline for each.
    """
    due = await get_sources_due_for_ingestion(limit=5)
    if not due:
        logger.debug("[Scheduler] No sources due for ingestion")
        return

    logger.info("[Scheduler] %d source(s) due for ingestion", len(due))

    for source in due:
        await run_source_ingestion(source)


async def job_process_retries() -> None:
    logger.debug("[Scheduler] process_retries")
    try:
        await run_pending_retries({})
    except Exception as exc:
        logger.exception("[Scheduler] Retry processing failed: %s", exc)


async def job_refresh_tokens() -> None:
    logger.debug("[Scheduler] refresh_expiring_tokens")
    try:
        rows = await fetch(
            "SELECT * FROM social_accounts WHERE is_active = TRUE AND platform = 'youtube'"
        )
        from app.models.schemas import SocialAccountInternal
        accounts = [SocialAccountInternal.model_validate(dict(r)) for r in rows]
        await refresh_expiring_tokens(accounts)
    except Exception as exc:
        logger.exception("[Scheduler] Token refresh failed: %s", exc)


async def job_queue_pending_analysis() -> None:
    if not settings.analysis_auto_run_enabled:
        logger.debug("[Scheduler] automatic analysis disabled")
        return

    try:
        pending = await get_workspaces_with_pending_analysis(
            limit=settings.analysis_scheduler_workspace_limit,
        )
        if not pending:
            logger.debug("[Scheduler] No workspaces with pending analysis")
            return

        logger.info("[Scheduler] %d workspace(s) have pending analysis", len(pending))
        for workspace in pending:
            run_id, run_status = await queue_analysis_run_for_workspace(
                workspace["workspace_id"],
                workspace["workspace_name"],
            )
            logger.info(
                "[Scheduler] queued analysis run=%s workspace=%s pending_comments=%s status=%s",
                run_id,
                workspace["workspace_name"],
                workspace["pending_comments"],
                run_status,
            )
            if run_status == "queued":
                launch_analysis_worker_background(workspace["workspace_id"], run_id)
    except Exception as exc:
        logger.exception("[Scheduler] Pending analysis queueing failed: %s", exc)


# ── Lifecycle ─────────────────────────────────────────────────────────────────

def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    first_ingest_at = datetime.now(timezone.utc) + timedelta(
        seconds=settings.scheduler_startup_delay_seconds,
    )

    scheduler.add_job(
        job_ingest_due_sources,
        trigger=IntervalTrigger(minutes=10),
        id="ingest_due_sources",
        name="Ingest due sources",
        replace_existing=True,
        max_instances=1,
        next_run_time=first_ingest_at,
    )
    scheduler.add_job(
        job_queue_pending_analysis,
        trigger=IntervalTrigger(minutes=settings.analysis_scheduler_interval_minutes),
        id="queue_pending_analysis",
        name="Queue pending comment analysis",
        replace_existing=True,
        max_instances=1,
        next_run_time=first_ingest_at + timedelta(minutes=1),
    )
    scheduler.add_job(
        job_process_retries,
        trigger=IntervalTrigger(minutes=5),
        id="process_retries",
        name="Process retry queue",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_refresh_tokens,
        trigger=IntervalTrigger(minutes=30),
        id="refresh_tokens",
        name="Refresh expiring OAuth tokens",
        replace_existing=True,
        max_instances=1,
    )
    return scheduler


def get_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = create_scheduler()
    return _scheduler


def start_scheduler() -> None:
    sched = get_scheduler()
    if not sched.running:
        sched.start()
        logger.info("[Scheduler] Started with %d jobs", len(sched.get_jobs()))


def scheduler_status() -> dict:
    if _scheduler is None:
        return {
            "enabled": settings.scheduler_enabled,
            "running": False,
            "jobs": [],
        }

    jobs = []
    for job in _scheduler.get_jobs():
        jobs.append(
            {
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time.isoformat()
                if job.next_run_time
                else None,
            }
        )

    return {
        "enabled": settings.scheduler_enabled,
        "running": _scheduler.running,
        "jobs": jobs,
    }


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("[Scheduler] Stopped")
    _scheduler = None
