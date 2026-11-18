# app/ingestion/ingestion_repository.py
"""
All database read/write operations for the ingestion pipeline.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.db.pool import execute, fetch, fetchrow, transaction
from app.models.ingestion_models import Comment, IngestionResult, Post

logger = logging.getLogger(__name__)


# ── Posts ─────────────────────────────────────────────────────────────────────

async def upsert_posts(posts: list[Post]) -> int:
    if not posts:
        return 0

    saved = 0
    async with transaction() as conn:
        for post in posts:
            if not post.source_id:
                logger.warning("[IngestionRepo] Skipping post with no source_id")
                continue

            await conn.execute(
                """
                INSERT INTO posts (
                    source_id, platform, platform_post_id, post_type,
                    title, description, thumbnail_url, published_at,
                    view_count, like_count, comment_count
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                ON CONFLICT (source_id, platform_post_id) DO UPDATE SET
                    title         = EXCLUDED.title,
                    description   = EXCLUDED.description,
                    thumbnail_url = EXCLUDED.thumbnail_url,
                    view_count    = EXCLUDED.view_count,
                    like_count    = EXCLUDED.like_count,
                    comment_count = EXCLUDED.comment_count,
                    updated_at    = NOW()
                """,
                post.source_id,
                post.platform,
                post.platform_post_id,
                post.post_type,
                post.title,
                post.description,
                post.thumbnail_url,
                post.published_at,
                post.view_count,
                post.like_count,
                post.comment_count,
            )
            saved += 1

    return saved
async def get_posts_pending_comment_ingestion(
    source_id: UUID,
    limit: int = 20,
) -> list[dict]:
    """
    Return posts that either have never had comments ingested or are due
    for re-ingestion (next_ingest_at has passed).
    Uses source_id for the new model.
    """
    rows = await fetch(
        """
        SELECT id, platform_post_id, comment_count
        FROM posts
        WHERE source_id = $1
          AND (
            comments_ingested = FALSE
            OR (next_ingest_at IS NOT NULL AND next_ingest_at <= NOW())
          )
        ORDER BY published_at DESC
        LIMIT $2
        """,
        source_id,
        limit,
    )
    return [dict(r) for r in rows]


async def mark_post_comments_ingested(
    post_id: UUID,
    next_ingest_hours: int = 24,
) -> None:
    """Mark a post's comments as fully ingested and schedule the next run."""
    next_at = datetime.now(tz=timezone.utc) + timedelta(hours=next_ingest_hours)
    await execute(
        """
        UPDATE posts
        SET comments_ingested = TRUE,
            last_ingested_at  = NOW(),
            next_ingest_at    = $1
        WHERE id = $2
        """,
        next_at,
        post_id,
    )


# ── Comments ──────────────────────────────────────────────────────────────────

async def bulk_insert_comments(comments: list[Comment]) -> int:
    """
    Bulk-insert comments.  Skips duplicates (same youtube_comment_id for
    the same job) via ON CONFLICT DO NOTHING.
    Returns the count of newly inserted rows.
    """
    if not comments:
        return 0

    saved = 0
    # Insert in batches of 200 to avoid very large transactions
    for i in range(0, len(comments), 200):
        batch = comments[i : i + 200]
        async with transaction() as conn:
            for c in batch:
                inserted_row = await conn.fetchrow(
                    """
                    INSERT INTO youtube_comments (
                        job_id, youtube_comment_id, author_name, author_channel_id,
                        text_original, text_cleaned, like_count, reply_count,
                        is_reply, parent_comment_id, published_at,
                        detected_language, is_spam, spam_score,
                        sentiment_label, sentiment_score, sentiment_confidence, topics
                    ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)
                    ON CONFLICT DO NOTHING
                    RETURNING id
                    """,
                    c.job_id,
                    c.youtube_comment_id,
                    c.author_name,
                    c.author_channel_id,
                    c.text_original,
                    c.text_cleaned,
                    c.like_count,
                    c.reply_count,
                    c.is_reply,
                    c.parent_comment_id,
                    c.published_at,
                    c.detected_language,
                    c.is_spam,
                    c.spam_score,
                    c.sentiment_label,
                    c.sentiment_score,
                    c.sentiment_confidence,
                    c.topics
                )
                
                saved_count = 1 if inserted_row else 0
                
                if saved_count > 0 and getattr(c, "aspect_scores", None):
                    comment_db_id = inserted_row["id"]
                    
                    # We need to map aspect names to their aspect_ids in the database 
                    # Assuming we can look them up or fetch them in memory
                    for aspect_data in c.aspect_scores:
                        aspect_name = aspect_data.get("aspect")
                        
                        # Find the aspect.id
                        aspect_record = await conn.fetchrow(
                            """
                            SELECT id FROM aspects 
                            WHERE name = $1 
                            LIMIT 1
                            """,
                            aspect_name
                        )
                        
                        if aspect_record:
                            # Map the score -1 to 1 based on sentiment word string
                            a_score = 0.0
                            if aspect_data.get("sentiment") == "positive": a_score = 1.0 * aspect_data.get("confidence", 0)
                            if aspect_data.get("sentiment") == "negative": a_score = -1.0 * aspect_data.get("confidence", 0)
                            
                            await conn.execute(
                                """
                                INSERT INTO comment_aspect_scores (
                                    comment_id, aspect_id, sentiment_score, 
                                    sentiment_label, confidence
                                ) VALUES ($1, $2, $3, $4, $5)
                                ON CONFLICT DO NOTHING
                                """,
                                comment_db_id,
                                aspect_record["id"],
                                a_score,
                                aspect_data.get("sentiment", "neutral"),
                                aspect_data.get("confidence", 0.0)
                            )

                if saved_count > 0:
                    saved += 1
                else:
                    logger.debug(
                        "[IngestionRepo] bulk_insert_comments: skipped/dup? result=%s youtube_comment_id=%s",
                        inserted_row, c.youtube_comment_id,
                    )

    return saved


# ── Ingestion Cursors ─────────────────────────────────────────────────────────

async def save_cursor(
    source_id: UUID,
    cursor_type: str,
    target_id: str,
    page_token: str | None,
    total_fetched: int,
) -> None:
    """Upsert the current page token so ingestion can resume on failure.
    Uses source_id for the new source-centric ingestion model.
    """
    # Partial unique index on (source_id, cursor_type, target_id) prevents
    # using ON CONFLICT with a column list. Do an atomic UPDATE-then-INSERT
    # inside a transaction instead to achieve upsert semantics.
    async with transaction() as conn:
        update_res = await conn.execute(
            """
            UPDATE ingestion_cursors
            SET page_token = $4,
                total_fetched = $5,
                last_updated_at = NOW()
            WHERE source_id = $1
              AND cursor_type = $2
              AND target_id = $3
            """,
            source_id,
            cursor_type,
            target_id,
            page_token,
            total_fetched,
        )
        # asyncpg returns a command tag like 'UPDATE <n>' — extract the number
        updated = 0
        if update_res:
            try:
                updated = int(update_res.split()[-1])
            except Exception:
                updated = 0

        if updated == 0:
            await conn.execute(
                """
                INSERT INTO ingestion_cursors
                    (source_id, cursor_type, target_id, page_token, total_fetched)
                VALUES ($1, $2, $3, $4, $5)
                """,
                source_id,
                cursor_type,
                target_id,
                page_token,
                total_fetched,
            )


async def get_cursor(
    source_id: UUID,
    cursor_type: str,
    target_id: str,
) -> tuple[str | None, int]:
    """
    Return (page_token, total_fetched_so_far) for a resume-able ingestion.
    Returns (None, 0) if no cursor exists (fresh start).
    """
    row = await fetchrow(
        """
        SELECT page_token, total_fetched
        FROM ingestion_cursors
        WHERE source_id = $1
          AND cursor_type = $2
          AND target_id   = $3
        """,
        source_id,
        cursor_type,
        target_id,
    )
    if not row:
        return None, 0
    return row["page_token"], row["total_fetched"]


async def clear_cursor(
    source_id: UUID,
    cursor_type: str,
    target_id: str,
) -> None:
    """Clear a cursor after successful completion."""
    await execute(
        """
        DELETE FROM ingestion_cursors
        WHERE source_id = $1
          AND cursor_type = $2
          AND target_id   = $3
        """,
        source_id,
        cursor_type,
        target_id,
    )


# ── Ingestion Job Log ─────────────────────────────────────────────────────────

async def create_job_log(
    source_id: UUID,
    job_type: str,
    target_id: str,
    attempt_number: int = 1,
    max_attempts: int = 3,
) -> UUID:
    """Open a new ingestion job log row. Returns the new log id.
    Uses source_id for the new source-centric ingestion model.
    """
    row = await fetchrow(
        """
        INSERT INTO ingestion_job_log
            (source_id, job_type, target_id,
             status, attempt_number, max_attempts)
        VALUES ($1, $2, $3, 'running', $4, $5)
        RETURNING id
        """,
        source_id,
        job_type,
        target_id,
        attempt_number,
        max_attempts,
    )
    return row["id"]


async def finish_job_log(
    log_id: UUID,
    result: IngestionResult,
    next_retry_at: datetime | None = None,
) -> None:
    """Close an ingestion job log row with the final result."""
    if result.error_code:
        status = "retrying" if next_retry_at else "failed"
    elif result.partial:
        status = "partial"
    else:
        status = "completed"

    await execute(
        """
        UPDATE ingestion_job_log SET
            status           = $1,
            items_fetched    = $2,
            items_saved      = $3,
            api_calls_made   = $4,
            quota_units_used = $5,
            error_code       = $6,
            error_message    = $7,
            next_retry_at    = $8,
            finished_at      = NOW()
        WHERE id = $9
        """,
        status,
        result.items_fetched,
        result.items_saved,
        result.api_calls_made,
        result.quota_units_used,
        result.error_code,
        result.error_message,
        next_retry_at,
        log_id,
    )


async def get_jobs_due_for_retry() -> list[dict]:
    """Return all failed jobs whose next_retry_at has passed."""
    rows = await fetch(
        """
        SELECT id, source_id, job_type, target_id,
               attempt_number, max_attempts, error_code, error_message
        FROM ingestion_job_log
        WHERE status = 'retrying'
          AND next_retry_at <= NOW()
        ORDER BY next_retry_at ASC
        LIMIT 5
        """,
    )
    return [dict(r) for r in rows]
