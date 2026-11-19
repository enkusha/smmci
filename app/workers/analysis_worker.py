"""DB-backed text analysis worker.

Run this in a separate process from the FastAPI server:

    python -m app.workers.analysis_worker

The worker treats unprocessed youtube_comments rows as its queue, runs the
heavy text-processing pipeline, and writes the enriched fields back to the DB.
"""
from __future__ import annotations

import argparse
import asyncio
import logging

import asyncpg
from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.config import settings
from app.db.pool import close_pool, execute, fetch, fetchrow, init_pool
from app.services.alert_repository import create_alert_if_not_open, resolve_open_alerts_for_condition
# The NLP pipeline (PyTorch, Transformers) is imported only when the worker
# starts, so the API can import this module (for the alert rules) without the
# heavy machine-learning libraries.
if TYPE_CHECKING:
    from app.services.analysis_pipeline.text_processing_pipeline import TextProcessingPipeline

logger = logging.getLogger(__name__)


NEGATIVE_SENTIMENT_ALERT_PCT = 40.0
LOW_AVERAGE_SENTIMENT_ALERT_SCORE = -0.35
SPAM_ALERT_PCT = 25.0
MIN_COMMENTS_FOR_ALERT = 10


def _threshold_or_default(value: Any, default: float) -> float:
    return float(default if value is None else value)


def _score_from_sentiment(label: str | None, confidence: float | None) -> float:
    confidence = confidence or 0.0
    if label == "positive":
        return confidence
    if label == "negative":
        return -confidence
    return 0.0


async def _fetch_brand_names(workspace_id: UUID) -> list[str]:
    """
    Return all brand name strings for a workspace: the connected channel name
    (from sources) plus every alias in workspace_brand_aliases.

    Used to gate sentiment analysis — comments that don't mention any of these
    names are marked neutral without running the heavy pipeline.
    """
    rows = await fetch(
        """
        SELECT DISTINCT name
        FROM (
            -- Channel names from sources linked to this workspace
            SELECT channel_name AS name
            FROM sources
            WHERE workspace_id = $1
              AND channel_name IS NOT NULL
              AND channel_name <> ''
            UNION ALL
            -- Explicit brand aliases
            SELECT alias AS name
            FROM workspace_brand_aliases
            WHERE workspace_id = $1
              AND alias IS NOT NULL
              AND alias <> ''
        ) combined
        """,
        workspace_id,
    )
    return [row["name"] for row in rows]


def _mentions_brand(text: str, brand_names: list[str]) -> bool:
    """
    Return True if *text* contains at least one brand name as a
    case-insensitive substring match.
    """
    if not brand_names:
        # No brand identity configured — treat every comment as relevant.
        return True
    text_lower = text.lower()
    return any(name.lower() in text_lower for name in brand_names)


async def _fetch_pending_comments(
    batch_size: int,
    workspace_name: str | None,
    workspace_id: UUID | None,
) -> list[dict[str, Any]]:
    filters = [
        """
        (
            yc.text_cleaned IS NULL
            OR yc.topics IS NULL
            OR yc.sentiment_label IS NULL
            OR yc.aspect_analysis_completed_at IS NULL
            OR EXISTS (
                SELECT 1
                FROM aspects pending_aspect
                WHERE pending_aspect.workspace_id = s.workspace_id
                  AND pending_aspect.is_active = TRUE
                  AND pending_aspect.updated_at > yc.aspect_analysis_completed_at
            )
        )
        """,
    ]
    args: list[Any] = [batch_size]

    if workspace_name:
        args.append(workspace_name)
        filters.append(f"w.name = ${len(args)}")

    if workspace_id:
        args.append(workspace_id)
        filters.append(f"w.id = ${len(args)}")

    where_sql = " AND ".join(filters)
    rows = await fetch(
        f"""
        SELECT
            yc.id,
            yc.job_id,
            yc.text_original,
            s.workspace_id,
            s.id AS source_id,
            -- Video title for brand-presence check
            p.title AS video_title,
            -- Thumbnail OCR text for brand-presence check (may be NULL)
            ps.ocr_text AS thumbnail_ocr_text,
            COALESCE(
                ARRAY_AGG(a.name ORDER BY a.name)
                    FILTER (WHERE a.id IS NOT NULL AND a.is_active = TRUE),
                ARRAY[]::TEXT[]
            ) AS aspects
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN sources s ON s.id = aj.source_id
        JOIN workspaces w ON w.id = s.workspace_id
        -- Resolve the post (video) this comment belongs to via the analysis job
        LEFT JOIN posts p
            ON p.source_id = aj.source_id
           AND p.platform_post_id = aj.target_id
        -- Thumbnail OCR results (may not exist yet)
        LEFT JOIN post_sentiment ps ON ps.post_id = p.id
        LEFT JOIN aspects a ON a.workspace_id = s.workspace_id
        WHERE {where_sql}
        GROUP BY yc.id, yc.job_id, yc.text_original, s.workspace_id, s.id,
                 p.title, ps.ocr_text
        ORDER BY yc.created_at ASC
        LIMIT $1
        """,
        *args,
    )
    return [dict(row) for row in rows]


async def _mark_comment_brand_irrelevant(comment_id: UUID, clean_text: str | None, language: str | None) -> None:
    """
    Write a neutral result for a comment that doesn't mention the brand.
    Marks it as fully processed so it won't be re-queued, but records
    zero confidence so callers can distinguish it from a genuine neutral.
    text_cleaned is set to '' (empty string, not NULL) so the IS NOT NULL
    check in the status endpoint counts it as processed.
    """
    await execute(
        """
        UPDATE youtube_comments
        SET
            text_cleaned = COALESCE($2, ''),
            detected_language = $3,
            is_spam = FALSE,
            spam_score = 0.0,
            sentiment_label = 'neutral',
            sentiment_confidence = 0.0,
            sentiment_score = 0.0,
            topics = ARRAY[]::TEXT[],
            aspect_analysis_completed_at = NOW()
        WHERE id = $1
        """,
        comment_id,
        clean_text,
        language,
    )


async def _update_comment(comment_id: UUID, result: dict[str, Any]) -> None:
    sentiment = result.get("sentiment") or {}
    label = sentiment.get("global_sentiment_label") or sentiment.get("overall_label", "neutral")
    confidence = float(
        sentiment.get("global_sentiment_confidence")
        if sentiment.get("global_sentiment_confidence") is not None
        else sentiment.get("overall_confidence") or 0.0
    )
    score = float(
        sentiment.get("global_sentiment_score")
        if sentiment.get("global_sentiment_score") is not None
        else _score_from_sentiment(label, confidence)
    )
    topics = result.get("topic_keywords") or []

    await execute(
        """
        UPDATE youtube_comments
        SET
            text_cleaned = $2,
            detected_language = $3,
            is_spam = $4,
            spam_score = $5,
            sentiment_label = $6,
            sentiment_confidence = $7,
            sentiment_score = $8,
            topics = $9,
            aspect_analysis_completed_at = NOW()
        WHERE id = $1
        """,
        comment_id,
        result.get("clean_text"),
        result.get("language"),
        bool(result.get("is_spam", False)),
        float(result.get("spam_score") or 0.0),
        label,
        confidence,
        score,
        topics,
    )


def _aspect_score(label: str | None, confidence: float | None) -> float:
    confidence = confidence or 0.0
    if label == "positive":
        return confidence
    if label == "negative":
        return -confidence
    return 0.0


async def _upsert_comment_aspect_scores(
    comment_id: UUID,
    workspace_id: UUID,
    result: dict[str, Any],
) -> None:
    sentiment = result.get("sentiment") or {}
    aspect_scores = sentiment.get("aspects") or []
    validated_names = [
        str(aspect.get("aspect")).strip()
        for aspect in aspect_scores
        if aspect.get("aspect")
    ]
    await execute(
        """
        DELETE FROM comment_aspect_scores cas
        USING aspects a
        WHERE cas.aspect_id = a.id
          AND cas.comment_id = $1
          AND a.workspace_id = $2
          AND a.is_active = TRUE
          AND NOT (a.name = ANY($3::text[]))
        """,
        comment_id,
        workspace_id,
        validated_names,
    )

    for aspect in aspect_scores:
        name = aspect.get("aspect")
        if not name:
            continue

        label = aspect.get("sentiment", "neutral")
        confidence = float(aspect.get("confidence") or 0.0)
        score = float(
            aspect.get("score")
            if aspect.get("score") is not None
            else _aspect_score(label, confidence)
        )
        await execute(
            """
            INSERT INTO comment_aspect_scores (
                comment_id,
                aspect_id,
                sentiment_score,
                sentiment_label,
                confidence
            )
            SELECT
                $1,
                a.id,
                $4,
                $5,
                $6
            FROM aspects a
            WHERE a.workspace_id = $2
              AND a.name = $3
              AND a.is_active = TRUE
            ON CONFLICT (comment_id, aspect_id) DO UPDATE SET
                sentiment_score = EXCLUDED.sentiment_score,
                sentiment_label = EXCLUDED.sentiment_label,
                confidence = EXCLUDED.confidence,
                scored_at = NOW()
            """,
            comment_id,
            workspace_id,
            name,
            score,
            label,
            confidence,
        )


async def _refresh_job_aggregates(job_ids: set[UUID]) -> None:
    for job_id in job_ids:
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
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE sentiment_label='positive') AS positive,
                    COUNT(*) FILTER (WHERE sentiment_label='neutral')  AS neutral,
                    COUNT(*) FILTER (WHERE sentiment_label='negative') AS negative,
                    AVG(sentiment_score) AS avg_score
                FROM youtube_comments
                WHERE job_id = $1
            ) AS counts
            WHERE aj.id = $1
            """,
            job_id,
        )


async def _refresh_aspect_summaries(source_ids: set[UUID]) -> None:
    for source_id in source_ids:
        await execute(
            """
            INSERT INTO aspect_summaries (
                workspace_id,
                source_id,
                aspect_id,
                total_mentions,
                positive_count,
                neutral_count,
                negative_count,
                avg_score,
                last_computed_at
            )
            SELECT
                s.workspace_id,
                s.id AS source_id,
                a.id AS aspect_id,
                COUNT(cas.id) AS total_mentions,
                COUNT(cas.id) FILTER (WHERE cas.sentiment_label = 'positive') AS positive_count,
                COUNT(cas.id) FILTER (WHERE cas.sentiment_label = 'neutral') AS neutral_count,
                COUNT(cas.id) FILTER (WHERE cas.sentiment_label = 'negative') AS negative_count,
                AVG(cas.sentiment_score) AS avg_score,
                NOW()
            FROM sources s
            JOIN aspects a ON a.workspace_id = s.workspace_id AND a.is_active = TRUE
            LEFT JOIN analysis_jobs aj ON aj.source_id = s.id
            LEFT JOIN youtube_comments yc ON yc.job_id = aj.id
            LEFT JOIN comment_aspect_scores cas
                ON cas.comment_id = yc.id
               AND cas.aspect_id = a.id
            WHERE s.id = $1
            GROUP BY s.workspace_id, s.id, a.id
            ON CONFLICT (source_id, aspect_id) DO UPDATE SET
                total_mentions = EXCLUDED.total_mentions,
                positive_count = EXCLUDED.positive_count,
                neutral_count = EXCLUDED.neutral_count,
                negative_count = EXCLUDED.negative_count,
                avg_score = EXCLUDED.avg_score,
                last_computed_at = NOW()
            """,
            source_id,
        )


async def _generate_source_alerts(source_ids: set[UUID]) -> None:
    for source_id in source_ids:
        row = await fetchrow(
            """
            SELECT
                s.workspace_id,
                COALESCE(s.video_title, s.channel_name, s.channel_url) AS source_name,
                COUNT(yc.id) AS total,
                COUNT(*) FILTER (WHERE yc.sentiment_label = 'negative') AS negative_count,
                AVG(yc.sentiment_score) AS avg_sentiment,
                COUNT(*) FILTER (
                    WHERE COALESCE(yc.is_spam, FALSE)
                       OR COALESCE(yc.spam_score, 0) > 0.6
                ) AS spam_count,
                COALESCE(was.negative_sentiment_pct, $2) AS negative_sentiment_pct,
                COALESCE(was.low_average_sentiment_score, $3) AS low_average_sentiment_score,
                COALESCE(was.spam_pct, $4) AS spam_pct_threshold,
                COALESCE(was.min_comments, $5) AS min_comments
            FROM sources s
            LEFT JOIN workspace_alert_settings was ON was.workspace_id = s.workspace_id
            JOIN analysis_jobs aj ON aj.source_id = s.id
            JOIN youtube_comments yc ON yc.job_id = aj.id
            WHERE s.id = $1
              AND yc.sentiment_label IS NOT NULL
            GROUP BY
                s.id,
                s.workspace_id,
                s.channel_name,
                s.channel_url,
                was.negative_sentiment_pct,
                was.low_average_sentiment_score,
                was.spam_pct,
                was.min_comments
            """,
            source_id,
            NEGATIVE_SENTIMENT_ALERT_PCT,
            LOW_AVERAGE_SENTIMENT_ALERT_SCORE,
            SPAM_ALERT_PCT,
            MIN_COMMENTS_FOR_ALERT,
        )
        if not row:
            continue

        data = dict(row)
        total = int(data["total"] or 0)
        min_comments = int(data.get("min_comments") or MIN_COMMENTS_FOR_ALERT)
        if total < min_comments:
            continue

        workspace_id = data["workspace_id"]
        source_name = data["source_name"] or "this source"
        negative_count = int(data["negative_count"] or 0)
        spam_count = int(data["spam_count"] or 0)
        avg_sentiment = float(data["avg_sentiment"] or 0.0)
        negative_threshold = _threshold_or_default(
            data.get("negative_sentiment_pct"),
            NEGATIVE_SENTIMENT_ALERT_PCT,
        )
        low_average_threshold = _threshold_or_default(
            data.get("low_average_sentiment_score"),
            LOW_AVERAGE_SENTIMENT_ALERT_SCORE,
        )
        spam_threshold = _threshold_or_default(
            data.get("spam_pct_threshold"),
            SPAM_ALERT_PCT,
        )
        negative_pct = round((negative_count / total) * 100, 1)
        spam_pct = round((spam_count / total) * 100, 1)

        if negative_pct >= negative_threshold:
            await create_alert_if_not_open(
                workspace_id=workspace_id,
                source_id=source_id,
                title="Negative sentiment spike",
                message=f"{negative_pct}% of analysed comments are negative for {source_name}.",
                detail=(
                    f"{negative_count} of {total} analysed comments are negative. "
                    "Review recent comments and topic drivers for this source."
                ),
                severity="high",
            )
        else:
            await resolve_open_alerts_for_condition(
                workspace_id=workspace_id,
                source_id=source_id,
                title="Negative sentiment spike",
            )

        if avg_sentiment <= low_average_threshold:
            await create_alert_if_not_open(
                workspace_id=workspace_id,
                source_id=source_id,
                title="Low average sentiment",
                message=f"Average sentiment for {source_name} dropped to {avg_sentiment:.2f}.",
                detail=(
                    "The source-level average sentiment score crossed the low-sentiment threshold. "
                    "Inspect negative comments and aspect summaries before the next ingest cycle."
                ),
                severity="high",
            )
        else:
            await resolve_open_alerts_for_condition(
                workspace_id=workspace_id,
                source_id=source_id,
                title="Low average sentiment",
            )

        if spam_pct >= spam_threshold:
            await create_alert_if_not_open(
                workspace_id=workspace_id,
                source_id=source_id,
                title="Spam activity spike",
                message=f"{spam_pct}% of analysed comments look spam-like for {source_name}.",
                detail=(
                    f"{spam_count} of {total} analysed comments crossed the spam threshold. "
                    "Use Comment Analysis with the spam filter to inspect examples."
                ),
                severity="medium",
            )
        else:
            await resolve_open_alerts_for_condition(
                workspace_id=workspace_id,
                source_id=source_id,
                title="Spam activity spike",
            )


async def _create_worker_run(
    workspace_id: UUID | None,
    workspace_name: str | None,
) -> UUID:
    row = await fetchrow(
        """
        INSERT INTO analysis_worker_runs (
            workspace_id,
            workspace_name,
            status,
            started_at
        )
        VALUES ($1, $2, 'running', NOW())
        RETURNING id
        """,
        workspace_id,
        workspace_name,
    )
    return row["id"]


async def _claim_worker_run(run_id: UUID) -> dict[str, Any] | None:
    row = await fetchrow(
        """
        UPDATE analysis_worker_runs
        SET status = 'running',
            started_at = COALESCE(started_at, NOW()),
            error_message = NULL
        WHERE id = $1 AND status = 'queued'
        RETURNING id, workspace_id, workspace_name
        """,
        run_id,
    )
    return dict(row) if row else None


async def _claim_next_queued_run() -> dict[str, Any] | None:
    row = await fetchrow(
        """
        WITH next_run AS (
            SELECT id
            FROM analysis_worker_runs
            WHERE status = 'queued'
            ORDER BY created_at ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        UPDATE analysis_worker_runs awr
        SET status = 'running',
            started_at = COALESCE(started_at, NOW()),
            error_message = NULL
        FROM next_run
        WHERE awr.id = next_run.id
        RETURNING awr.id, awr.workspace_id, awr.workspace_name
        """
    )
    return dict(row) if row else None


async def _mark_worker_run_finished(
    run_id: UUID,
    status: str,
    processed_count: int,
    error_message: str | None = None,
) -> None:
    await execute(
        """
        UPDATE analysis_worker_runs
        SET status = $2,
            processed_count = $3,
            error_message = $4,
            completed_at = NOW()
        WHERE id = $1
        """,
        run_id,
        status,
        processed_count,
        error_message,
    )


async def _update_worker_run_progress(run_id: UUID, processed_count: int) -> None:
    await execute(
        """
        UPDATE analysis_worker_runs
        SET processed_count = $2
        WHERE id = $1
        """,
        run_id,
        processed_count,
    )


async def _touch_worker_run(run_id: UUID, processed_count: int | None = None) -> None:
    if processed_count is None:
        await execute(
            """
            UPDATE analysis_worker_runs
            SET updated_at = NOW()
            WHERE id = $1 AND status = 'running'
            """,
            run_id,
        )
        return

    await execute(
        """
        UPDATE analysis_worker_runs
        SET processed_count = $2,
            updated_at = NOW()
        WHERE id = $1 AND status = 'running'
        """,
        run_id,
        processed_count,
    )


async def _heartbeat_worker_run(run_id: UUID, get_processed_count) -> None:
    try:
        while True:
            await asyncio.sleep(15)
            await _touch_worker_run(run_id, get_processed_count())
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning("[AnalysisWorker] Heartbeat failed for run=%s: %s", run_id, exc)


async def process_batch(
    pipeline: TextProcessingPipeline,
    batch_size: int,
    workspace_name: str | None,
    workspace_id: UUID | None,
) -> int:
    comments = await _fetch_pending_comments(batch_size, workspace_name, workspace_id)
    if not comments:
        return 0

    processed_count = 0
    changed_jobs: set[UUID] = set()
    changed_sources: set[UUID] = set()

    # Cache brand names per workspace to avoid repeated DB calls within a batch.
    brand_names_cache: dict[UUID, list[str]] = {}

    async def _get_brand_names(ws_id: UUID) -> list[str]:
        if ws_id not in brand_names_cache:
            brand_names_cache[ws_id] = await _fetch_brand_names(ws_id)
        return brand_names_cache[ws_id]

    # Separate comments into brand-relevant and brand-irrelevant before
    # running the heavy pipeline.
    relevant: list[dict[str, Any]] = []
    irrelevant: list[dict[str, Any]] = []

    for comment in comments:
        if not settings.analysis_require_brand_mention:
            relevant.append(comment)
            continue

        ws_id = comment["workspace_id"]
        brand_names = await _get_brand_names(ws_id)

        # Build the combined text surface to check: comment + video title + thumbnail OCR
        surfaces = [
            comment.get("text_original") or "",
            comment.get("video_title") or "",
            comment.get("thumbnail_ocr_text") or "",
        ]
        combined_surface = " ".join(s for s in surfaces if s)

        if _mentions_brand(combined_surface, brand_names):
            relevant.append(comment)
        else:
            irrelevant.append(comment)

    # Fast-path: mark brand-irrelevant comments as neutral without running the pipeline.
    for row in irrelevant:
        await _mark_comment_brand_irrelevant(row["id"], clean_text=None, language=None)
        changed_jobs.add(row["job_id"])
        changed_sources.add(row["source_id"])
        processed_count += 1

    if irrelevant:
        logger.info(
            "[AnalysisWorker] %d comment(s) marked neutral (no brand mention)",
            len(irrelevant),
        )

    # Full pipeline for brand-relevant comments, grouped by workspace/aspects.
    grouped: dict[tuple[UUID, tuple[str, ...]], list[dict[str, Any]]] = {}
    for comment in relevant:
        key = (comment["workspace_id"], tuple(comment.get("aspects") or []))
        grouped.setdefault(key, []).append(comment)

    for (_, aspects), group in grouped.items():
        texts = [row["text_original"] or "" for row in group]
        results = await asyncio.to_thread(
            pipeline.process_and_cluster_batch,
            texts,
            list(aspects),
        )
        for row, result in zip(group, results):
            await _update_comment(row["id"], result)
            await _upsert_comment_aspect_scores(
                row["id"],
                row["workspace_id"],
                result,
            )
            changed_jobs.add(row["job_id"])
            changed_sources.add(row["source_id"])
            processed_count += 1

    await _refresh_job_aggregates(changed_jobs)
    await _refresh_aspect_summaries(changed_sources)
    await _generate_source_alerts(changed_sources)
    return processed_count


async def _process_until_empty(
    pipeline: TextProcessingPipeline,
    batch_size: int,
    workspace_name: str | None,
    workspace_id: UUID | None,
    max_batches: int | None,
    run_id: UUID | None = None,
) -> int:
    total_processed = 0
    batches_processed = 0
    heartbeat_task = (
        asyncio.create_task(_heartbeat_worker_run(run_id, lambda: total_processed))
        if run_id
        else None
    )
    try:
        while True:
            if run_id:
                await _touch_worker_run(run_id, total_processed)
            processed = await process_batch(
                pipeline=pipeline,
                batch_size=batch_size,
                workspace_name=workspace_name,
                workspace_id=workspace_id,
            )
            total_processed += processed
            if processed:
                batches_processed += 1
                if run_id:
                    await _touch_worker_run(run_id, total_processed)
            if processed:
                logger.info("[AnalysisWorker] Processed %d comments", processed)
            if processed == 0:
                break
            if max_batches is not None and batches_processed >= max_batches:
                logger.info(
                    "[AnalysisWorker] Reached max_batches=%d for this run",
                    max_batches,
                )
                break
        return total_processed
    finally:
        if heartbeat_task:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass


async def _queue_follow_up_if_capped(run: dict[str, Any], total_processed: int, args: argparse.Namespace) -> bool:
    """
    A run stops after max_batches x batch_size comments. If it hit that cap,
    more comments are probably waiting, so queue the next run for the same
    workspace right away. This keeps analysis going until everything is
    processed even when the background scheduler is disabled. The queue
    function de-duplicates, and a follow-up that finds nothing ends the chain.
    Returns True when a follow-up run was queued.
    """
    if not args.max_batches or not run.get("workspace_id"):
        return False
    if total_processed < args.batch_size * args.max_batches:
        return False
    from app.services.analysis_run_repository import queue_analysis_run_for_workspace

    next_id, status = await queue_analysis_run_for_workspace(run["workspace_id"], run.get("workspace_name"))
    logger.info(
        "[AnalysisWorker] Run %s hit its cap (%d comments); follow-up run %s is %s",
        run["id"], total_processed, next_id, status,
    )
    return status == "queued"


async def run_worker(args: argparse.Namespace) -> None:
    await init_pool()
    try:
        logger.info("[AnalysisWorker] Loading text processing pipeline...")
        from app.services.analysis_pipeline.text_processing_pipeline import TextProcessingPipeline

        pipeline = TextProcessingPipeline()
        logger.info("[AnalysisWorker] Ready")

        requested_run_id = UUID(args.run_id) if args.run_id else None
        workspace_id = UUID(args.workspace_id) if args.workspace_id else None

        if requested_run_id:
            claimed = await _claim_worker_run(requested_run_id)
            if not claimed:
                logger.info("[AnalysisWorker] Run %s is no longer queued; skipping", requested_run_id)
                return

            total_processed = await _process_until_empty(
                pipeline=pipeline,
                batch_size=args.batch_size,
                workspace_name=claimed.get("workspace_name") or args.workspace_name,
                workspace_id=claimed.get("workspace_id") or workspace_id,
                max_batches=args.max_batches,
                run_id=requested_run_id,
            )
            await _mark_worker_run_finished(requested_run_id, "completed", total_processed)
            # Capped one-shot run: queue the rest for the persistent worker.
            await _queue_follow_up_if_capped(
                {**claimed, "id": requested_run_id, "workspace_id": claimed.get("workspace_id") or workspace_id},
                total_processed,
                args,
            )
            return

        if args.once:
            run_id = await _create_worker_run(workspace_id, args.workspace_name)
            total_processed = 0
            try:
                total_processed = await _process_until_empty(
                    pipeline=pipeline,
                    batch_size=args.batch_size,
                    workspace_name=args.workspace_name,
                    workspace_id=workspace_id,
                    max_batches=args.max_batches,
                    run_id=run_id,
                )
                if total_processed == 0:
                    logger.info("[AnalysisWorker] No pending comments")
                await _mark_worker_run_finished(run_id, "completed", total_processed)
            except Exception as exc:
                await _mark_worker_run_finished(run_id, "failed", total_processed, str(exc))
                raise
            return

        while True:
            queued_run = await _claim_next_queued_run_safely()
            if queued_run:
                run_id = queued_run["id"]
                total_processed = 0
                try:
                    total_processed = await _process_until_empty(
                        pipeline=pipeline,
                        batch_size=args.batch_size,
                        workspace_name=queued_run.get("workspace_name"),
                        workspace_id=queued_run.get("workspace_id"),
                        max_batches=args.max_batches,
                        run_id=run_id,
                    )
                    await _mark_worker_run_finished(run_id, "completed", total_processed)
                except _CONNECTION_ERRORS as exc:
                    # The database went away mid-run; the run is picked up again
                    # by the stale-run check once the connection is back.
                    logger.warning("[AnalysisWorker] Run %s interrupted: database connection lost (%s)", run_id, exc.__class__.__name__)
                except Exception as exc:
                    try:
                        await _mark_worker_run_finished(run_id, "failed", total_processed, str(exc))
                    except _CONNECTION_ERRORS:
                        logger.warning("[AnalysisWorker] Could not record failure of run %s: database connection lost", run_id)
                    logger.exception("[AnalysisWorker] Run %s failed", run_id)
            else:
                logger.debug("[AnalysisWorker] No queued runs")
            await asyncio.sleep(args.poll_interval)
    finally:
        await close_pool()


# Errors meaning the database connection was lost (for example when a managed
# database pauses after being idle). The worker waits and tries again.
_CONNECTION_ERRORS = (
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.InterfaceError,
    asyncpg.exceptions.CannotConnectNowError,
    ConnectionError,
    OSError,
    asyncio.TimeoutError,
)


async def _claim_next_queued_run_safely() -> dict[str, Any] | None:
    """Like _claim_next_queued_run, but a lost database connection is not fatal."""
    try:
        return await _claim_next_queued_run()
    except _CONNECTION_ERRORS as exc:
        logger.warning("[AnalysisWorker] Database connection lost (%s); retrying on the next poll", exc.__class__.__name__)
        return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run comment text analysis worker")
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--max-batches", type=int, default=None)
    parser.add_argument("--poll-interval", type=float, default=15.0)
    parser.add_argument("--workspace-name")
    parser.add_argument("--workspace-id")
    parser.add_argument("--run-id")
    parser.add_argument("--once", action="store_true")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    asyncio.run(run_worker(parse_args()))


if __name__ == "__main__":
    main()
