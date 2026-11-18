# app/ingestion/comment_pipeline.py
"""
Comment ingestion pipeline.

Flow:
  1. Load resume cursor for this video
  2. Page through commentThreads.list
  3. Normalise each thread (top-level + inline replies) into Comment models
  4. Bulk-insert into youtube_comments (skip duplicates)
  5. Save cursor after each page
  6. Mark post as ingested on clean completion
  7. Update analysis_job aggregate counts
"""
from __future__ import annotations

import logging
from uuid import UUID

from app.config import settings
from app.db.pool import execute, fetch
from app.ingestion.ingestion_repository import (
    bulk_insert_comments,
    clear_cursor,
    create_job_log,
    finish_job_log,
    get_cursor,
    mark_post_comments_ingested,
    save_cursor,
)
from app.ingestion.normalizer import normalize_comment_thread
from app.ingestion.youtube_client import (
    CommentsDisabledError,
    QuotaExceededError,
    RateLimitError,
    YouTubeAPIError,
    YouTubeClient,
)
from app.models.ingestion_models import CommentIngestionConfig, IngestionResult
from app.services.analysis_run_repository import (
    launch_analysis_worker_background,
    queue_analysis_run_for_source,
)

logger = logging.getLogger(__name__)

CURSOR_TYPE = "video_comments"

_text_processing_pipeline = None

POSITIVE_WORDS = (
    "amazing",
    "awesome",
    "best",
    "excellent",
    "good",
    "great",
    "love",
    "loved",
    "perfect",
    "thanks",
    "thank you",
    "wow",
)
NEGATIVE_WORDS = (
    "awful",
    "bad",
    "boring",
    "broken",
    "disappointing",
    "hate",
    "hated",
    "horrible",
    "problem",
    "scam",
    "terrible",
    "trash",
    "worst",
)


def apply_lightweight_text_signals(comment) -> None:
    text = (comment.text_original or "").lower()
    positive_hits = sum(1 for word in POSITIVE_WORDS if word in text)
    negative_hits = sum(1 for word in NEGATIVE_WORDS if word in text)

    if positive_hits > negative_hits:
        comment.sentiment_label = "positive"
        comment.sentiment_confidence = min(0.9, 0.45 + positive_hits * 0.1)
        comment.sentiment_score = comment.sentiment_confidence
    elif negative_hits > positive_hits:
        comment.sentiment_label = "negative"
        comment.sentiment_confidence = min(0.9, 0.45 + negative_hits * 0.1)
        comment.sentiment_score = -comment.sentiment_confidence
    else:
        comment.sentiment_label = "neutral"
        comment.sentiment_confidence = 0.35
        comment.sentiment_score = 0.0


def get_text_processing_pipeline():
    global _text_processing_pipeline
    if _text_processing_pipeline is None:
        logger.info("[CommentPipeline] Initializing Text Processing Pipeline for the first time...")
        from app.services.analysis_pipeline.text_processing_pipeline import TextProcessingPipeline
        _text_processing_pipeline = TextProcessingPipeline()
        logger.info("[CommentPipeline] Text Processing Pipeline initialized.")
    return _text_processing_pipeline


async def _update_job_aggregates(job_id: UUID) -> None:
    """
    Recompute aggregate sentiment counts on analysis_jobs from the
    youtube_comments table.  Called after each comment ingestion run.
    """
    await execute(
        """
        UPDATE analysis_jobs aj
        SET
            total_comments = counts.total,
            positive_count = counts.positive,
            neutral_count  = counts.neutral,
            negative_count = counts.negative,
            avg_sentiment  = counts.avg_score,
            sentiment_label = CASE
                WHEN counts.avg_score >=  0.05 THEN 'positive'
                WHEN counts.avg_score <= -0.05 THEN 'negative'
                ELSE 'neutral'
            END,
            updated_at = NOW()
        FROM (
            SELECT
                COUNT(*)                                       AS total,
                COUNT(*) FILTER (WHERE sentiment_label='positive') AS positive,
                COUNT(*) FILTER (WHERE sentiment_label='neutral')  AS neutral,
                COUNT(*) FILTER (WHERE sentiment_label='negative') AS negative,
                AVG(sentiment_score)                           AS avg_score
            FROM youtube_comments
            WHERE job_id = $1
        ) AS counts
        WHERE aj.id = $1
        """,
        job_id,
    )


async def _queue_analysis_for_new_comments(source_id: UUID, total_saved: int) -> None:
    if not settings.analysis_auto_run_enabled or total_saved <= 0:
        return

    try:
        queued = await queue_analysis_run_for_source(source_id)
        if not queued:
            logger.warning(
                "[CommentPipeline] Could not queue analysis for source=%s: source not found",
                source_id,
            )
            return

        run_id, run_status, workspace_id = queued
        logger.info(
            "[CommentPipeline] analysis run=%s source=%s status=%s",
            run_id,
            source_id,
            run_status,
        )
        if run_status == "queued":
            launch_analysis_worker_background(workspace_id, run_id)
    except Exception as exc:
        logger.exception(
            "[CommentPipeline] Failed to queue analysis for source=%s: %s",
            source_id,
            exc,
        )


async def run_comment_ingestion(
    config: CommentIngestionConfig,
    user_id: UUID,
    post_id: UUID | None = None,
) -> IngestionResult:
    """
    Ingest comments for a single YouTube video.

    Args:
        config: Ingestion config (source_id, job_id, video_id, limits)
        user_id: Owning user — needed to refresh OAuth tokens
        post_id: If provided, marks the post as ingested on completion
    """
    cursor_target_id = str(post_id) if post_id else config.video_id

    log_id = await create_job_log(
        source_id=config.source_id,
        job_type=CURSOR_TYPE,
        target_id=config.video_id,
    )

    client = YouTubeClient(
        source_id=config.source_id,
        user_id=user_id,
    )

    result = IngestionResult(success=False)

    # Fetch aspect labels from the database for this workspace source
    aspect_rows = await fetch(
        '''
        SELECT a.name 
        FROM aspects a 
        JOIN sources s ON s.workspace_id = a.workspace_id 
        WHERE s.id = $1 AND a.is_active = TRUE
        ''',
        config.source_id
    )
    aspect_list = [r["name"] for r in aspect_rows]

    try:
        page_token, already_fetched = await get_cursor(
            config.source_id, CURSOR_TYPE, cursor_target_id
        )
        if page_token:
            logger.info(
                "[CommentPipeline] Resuming video=%s already_fetched=%d",
                config.video_id, already_fetched,
            )

        total_fetched = already_fetched
        total_saved = 0

        while total_fetched < config.max_comments:
            remaining = config.max_comments - total_fetched
            page_size = min(remaining, 100)

            threads, next_page_token = await client.get_comment_threads(
                video_id=config.video_id,
                max_results=page_size,
                page_token=page_token,
                language=config.language_filter,
            )

            if not threads:
                break

            # Normalise all threads (top-level + inline replies)
            comments = []
            for thread in threads:
                comments.extend(normalize_comment_thread(thread, config.job_id))

            # Optional heavy NLP processing. Keep this disabled in local
            # scheduler runs unless you explicitly want model loading/CPU work
            # in the API process.
            if comments and settings.ingestion_run_text_processing:
                import asyncio
                tp = get_text_processing_pipeline()
                processed = await asyncio.to_thread(
                    tp.process_and_cluster_batch,
                    [c.text_original for c in comments],
                    aspect_list,
                )
                
                # Zip and update normalized comments with their text processing insights
                for c, p in zip(comments, processed):
                    c.text_cleaned = p.get("clean_text")
                    c.detected_language = p.get("language")
                    c.is_spam = p.get("is_spam", False)
                    c.spam_score = p.get("spam_score", 0.0)
                    c.topics = p.get("topic_keywords", [])
                    
                    sentiment = p.get("sentiment", {})
                    c.sentiment_label = sentiment.get("overall_label", "neutral")
                    c.sentiment_confidence = sentiment.get("overall_confidence", 0.0)
                    c.aspect_scores = sentiment.get("aspects", [])
                    
                    # Convert label to a loose numerical score
                    if c.sentiment_label == "positive":
                        c.sentiment_score = 1.0 * c.sentiment_confidence
                    elif c.sentiment_label == "negative":
                        c.sentiment_score = -1.0 * c.sentiment_confidence
                    else:
                        c.sentiment_score = 0.0
            elif comments:
                for comment in comments:
                    apply_lightweight_text_signals(comment)
                logger.info(
                    "[CommentPipeline] Heavy text processing disabled; applied lightweight signals to %d comments",
                    len(comments),
                )

            saved = await bulk_insert_comments(comments)
            total_fetched += len(threads)
            total_saved += saved

            logger.info(
                "[CommentPipeline] video=%s page done: threads=%d comments=%d "
                "saved=%d quota=%d",
                config.video_id, len(threads), len(comments),
                saved, client.quota.used,
            )

            # Persist cursor after every page
            await save_cursor(
                config.source_id,
                CURSOR_TYPE,
                cursor_target_id,
                next_page_token,
                total_fetched,
            )

            page_token = next_page_token
            if not next_page_token:
                break

        # Clean completion
        await clear_cursor(config.source_id, CURSOR_TYPE, cursor_target_id)

        if post_id:
            await mark_post_comments_ingested(post_id)

        # Refresh aggregate counts on the parent analysis job
        await _update_job_aggregates(config.job_id)

        result = IngestionResult(
            success=True,
            items_fetched=total_fetched,
            items_saved=total_saved,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
        )
        logger.info(
            "[CommentPipeline] Completed video=%s fetched=%d saved=%d quota=%d",
            config.video_id, total_fetched, total_saved, client.quota.used,
        )
        await _queue_analysis_for_new_comments(config.source_id, total_saved)

    except CommentsDisabledError as exc:
        # Not an error — just skip and mark the post done so we don't retry it
        logger.info("[CommentPipeline] Comments disabled for video=%s", config.video_id)
        if post_id:
            await mark_post_comments_ingested(post_id, next_ingest_hours=168)  # re-check weekly
        result = IngestionResult(
            success=True,   # Treat as success so the job isn't retried
            items_fetched=0,
            items_saved=0,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code="commentsDisabled",
            error_message="Comments are disabled on this video.",
        )

    except QuotaExceededError as exc:
        logger.error("[CommentPipeline] Quota exceeded video=%s: %s", config.video_id, exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
            partial=True,
        )

    except RateLimitError as exc:
        logger.warning("[CommentPipeline] Rate limited video=%s: %s", config.video_id, exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
            partial=True,
        )

    except YouTubeAPIError as exc:
        logger.error("[CommentPipeline] API error video=%s: %s", config.video_id, exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
        )

    except Exception as exc:
        logger.exception("[CommentPipeline] Unexpected error video=%s: %s", config.video_id, exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code="internal_error",
            error_message=str(exc),
        )

    finally:
        from app.ingestion.retry import compute_next_retry
        next_retry = None
        if not result.success:
            next_retry = compute_next_retry(
                result,
                attempt=1,
                job_type=CURSOR_TYPE,
                target_id=config.video_id,
                source_id=str(config.source_id),
            )
        await finish_job_log(log_id, result, next_retry_at=next_retry)

    return result
