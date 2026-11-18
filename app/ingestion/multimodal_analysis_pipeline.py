# app/ingestion/multimodal_analysis_pipeline.py
"""
Multimodal analysis pipeline.

Runs VisionPipeline on:
  1. Ingested YouTube comments (text NLP analysis via NlpPipeline)
  2. Video post thumbnails (image OCR + feature extraction + multimodal fusion)

Both are idempotent — re-runs skip already-analysed rows.

Scheduled automatically after ingestion in job_ingest_due_sources().
Can also be triggered manually via POST /ingestion/analyze.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from uuid import UUID

from app.db.pool import execute, fetch, fetchrow
from app.services.analysis_pipeline.vision_pipeline import VisionPipeline, VisionConfig

logger = logging.getLogger(__name__)


# ── Result types ────────────────────────────────────────────────────────────────

@dataclass
class CommentAnalysisResult:
    success: bool
    comments_analyzed: int = 0
    comments_updated: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class PostThumbnailAnalysisResult:
    success: bool
    posts_analyzed: int = 0
    posts_updated: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class MultimodalAnalysisResult:
    comments: CommentAnalysisResult
    thumbnails: PostThumbnailAnalysisResult
    total_analyzed: int = 0

    @property
    def success(self) -> bool:
        return self.comments.success and self.thumbnails.success


# ── Comment analysis ──────────────────────────────────────────────────────────

async def _analyze_comments_for_job(job_id: UUID) -> CommentAnalysisResult:
    """
    Fetch all unanalysed comments for a job and run VisionPipeline on each.
    Updates youtube_comments rows with detected_language, sentiment scores, and label.
    """
    # Fetch unanalysed comments
    rows = await fetch(
        """
        SELECT id, text_original
        FROM youtube_comments
        WHERE job_id = $1 AND sentiment_label IS NULL
        ORDER BY published_at ASC
        LIMIT 500
        """,
        job_id,
    )

    if not rows:
        logger.debug("[MultimodalAnalysis] No unanalysed comments for job=%s", job_id)
        return CommentAnalysisResult(success=True, comments_analyzed=0)

    logger.info(
        "[MultimodalAnalysis] Analysing %d comments for job=%s",
        len(rows), job_id,
    )

    pipeline = VisionPipeline(config=VisionConfig(use_nlp_for_text=True))
    updated = 0
    errors = []

    for row in rows:
        comment_id = row["id"]
        text = row["text_original"] or ""

        try:
            result = pipeline.process_comment_with_image(
                comment_text=text,
                image_source=None,  # YouTube comments have no inline images
            )

            text_insights = result.get("text_insights", {})
            sentiment = text_insights.get("sentiment", {})
            combined = result.get("combined_sentiment", {})

            # Determine final sentiment
            if sentiment:
                label = sentiment.get("label", "neutral")
                confidence = sentiment.get("confidence", 0.0)
            elif combined:
                label = combined.get("label", "neutral")
                confidence = combined.get("confidence", 0.0)
            else:
                label = "neutral"
                confidence = 0.0

            # Map label to score
            score_map = {"negative": -1.0, "neutral": 0.0, "positive": 1.0}
            score = score_map.get(label, 0.0) * confidence

            # Language
            language = text_insights.get("language", "unknown")

            await execute(
                """
                UPDATE youtube_comments SET
                    detected_language       = $2,
                    text_sentiment_score    = $3,
                    image_sentiment_score   = NULL,
                    combined_sentiment_score = $3,
                    sentiment_label         = $4
                WHERE id = $1
                """,
                comment_id,
                language,
                score,
                label,
            )
            updated += 1

        except Exception as exc:
            logger.warning(
                "[MultimodalAnalysis] Comment %s failed: %s",
                comment_id, exc,
            )
            errors.append(f"comment {comment_id}: {exc}")

    logger.info(
        "[MultimodalAnalysis] Job=%s analysed=%d updated=%d errors=%d",
        job_id, len(rows), updated, len(errors),
    )
    return CommentAnalysisResult(
        success=len(errors) == 0,
        comments_analyzed=len(rows),
        comments_updated=updated,
        errors=errors,
    )


# ── Post thumbnail analysis ─────────────────────────────────────────────────────

async def _analyze_thumbnails_for_source(source_id: UUID) -> PostThumbnailAnalysisResult:
    """
    Fetch all posts with thumbnails for a source that haven't yet been
    analysed and run VisionPipeline.process_image() on each thumbnail URL.
    Results are stored in the post_sentiment table.
    """
    # Fetch posts with thumbnails that haven't been analysed
    rows = await fetch(
        """
        SELECT p.id, p.platform_post_id, p.thumbnail_url, p.title
        FROM posts p
        LEFT JOIN post_sentiment ps ON ps.post_id = p.id
        WHERE p.source_id = $1
          AND p.thumbnail_url IS NOT NULL
          AND ps.id IS NULL
        ORDER BY p.published_at DESC
        LIMIT 100
        """,
        source_id,
    )

    if not rows:
        logger.debug(
            "[MultimodalAnalysis] No unanalysed thumbnails for source=%s",
            source_id,
        )
        return PostThumbnailAnalysisResult(success=True, posts_analyzed=0)

    logger.info(
        "[MultimodalAnalysis] Analysing %d thumbnails for source=%s",
        len(rows), source_id,
    )

    pipeline = VisionPipeline(config=VisionConfig(use_nlp_for_text=False))
    updated = 0
    errors = []

    for row in rows:
        post_id = row["id"]
        thumbnail_url = row["thumbnail_url"]
        caption = row["title"]

        try:
            result = pipeline.process_image(
                image_source=thumbnail_url,
                caption=caption,
            )

            vision = result.get("vision", {})
            sentiment = vision.get("sentiment", {})
            combined = result.get("combined_sentiment", {})
            ocr = result.get("ocr", {})
            image_features = result.get("image_features", {})

            # Final sentiment label + confidence
            if sentiment:
                label = sentiment.get("label", "neutral")
                confidence = sentiment.get("confidence", 0.0)
            elif combined:
                label = combined.get("label", "neutral")
                confidence = combined.get("confidence", 0.0)
            else:
                label = "neutral"
                confidence = 0.0

            score_map = {"negative": -1.0, "neutral": 0.0, "positive": 1.0}
            score = score_map.get(label, 0.0) * confidence

            # Serialize objects and colors as JSON strings (stored as TEXT in Postgres)
            objects = image_features.get("objects", [])
            dominant_colors = image_features.get("dominant_colors", [])

            await execute(
                """
                INSERT INTO post_sentiment (
                    post_id, thumbnail_url,
                    vision_sentiment_label, vision_sentiment_confidence,
                    vision_sentiment_score,
                    ocr_text, ocr_confidence,
                    detected_objects, dominant_colors,
                    combined_text, summary
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                ON CONFLICT (post_id) DO UPDATE SET
                    vision_sentiment_label    = EXCLUDED.vision_sentiment_label,
                    vision_sentiment_confidence = EXCLUDED.vision_sentiment_confidence,
                    vision_sentiment_score    = EXCLUDED.vision_sentiment_score,
                    ocr_text                  = EXCLUDED.ocr_text,
                    ocr_confidence            = EXCLUDED.ocr_confidence,
                    detected_objects          = EXCLUDED.detected_objects,
                    dominant_colors           = EXCLUDED.dominant_colors,
                    combined_text            = EXCLUDED.combined_text,
                    summary                  = EXCLUDED.summary,
                    processed_at             = NOW()
                """,
                post_id,
                thumbnail_url,
                label,
                confidence,
                score,
                ocr.get("text", "") or None,
                ocr.get("confidence", 0.0),
                str(objects)[:1000],          # cap at 1000 chars
                ",".join(dominant_colors[:5]),  # top 5 colors
                vision.get("combined_text", "") or None,
                vision.get("summary", "") or None,
            )
            updated += 1

        except Exception as exc:
            logger.warning(
                "[MultimodalAnalysis] Post %s thumbnail failed: %s",
                post_id, exc,
            )
            errors.append(f"post {post_id}: {exc}")

    logger.info(
        "[MultimodalAnalysis] Source=%s thumbnail analysed=%d updated=%d errors=%d",
        source_id, len(rows), updated, len(errors),
    )
    return PostThumbnailAnalysisResult(
        success=len(errors) == 0,
        posts_analyzed=len(rows),
        posts_updated=updated,
        errors=errors,
    )


# ── Public API ────────────────────────────────────────────────────────────────

async def run_multimodal_analysis(
    job_id: UUID,
    source_id: UUID,
) -> MultimodalAnalysisResult:
    """
    Run full multimodal analysis pipeline:
      1. Analyse ingested comments (text NLP via VisionPipeline)
      2. Analyse video post thumbnails (image OCR + features via VisionPipeline)
      3. Refresh multimodal aggregates on the analysis job

    Idempotent — re-running skips already-analysed rows.
    """
    logger.info(
        "[MultimodalAnalysis] Starting job=%s source=%s",
        job_id, source_id,
    )

    comment_result = await _analyze_comments_for_job(job_id)
    thumbnail_result = await _analyze_thumbnails_for_source(source_id)

    # Refresh aggregates on analysis_jobs
    await _update_multimodal_aggregates(job_id)

    total = comment_result.comments_analyzed + thumbnail_result.posts_analyzed
    result = MultimodalAnalysisResult(
        comments=comment_result,
        thumbnails=thumbnail_result,
        total_analyzed=total,
    )

    logger.info(
        "[MultimodalAnalysis] Done job=%s source=%s total=%d success=%s",
        job_id, source_id, total, result.success,
    )
    return result


async def run_post_thumbnail_analysis(source_id: UUID) -> PostThumbnailAnalysisResult:
    """
    Analyse video thumbnails for a source (called after post ingestion).
    Does NOT refresh aggregates — caller is responsible for that.
    """
    return await _analyze_thumbnails_for_source(source_id)


async def _update_multimodal_aggregates(job_id: UUID) -> None:
    """
    Recompute and update multimodal aggregate counts on analysis_jobs.
    Called after comment analysis completes.
    """
    await execute(
        """
        UPDATE analysis_jobs aj
        SET
            multimodal_positive_count = counts.positive,
            multimodal_neutral_count  = counts.neutral,
            multimodal_negative_count  = counts.negative,
            avg_multimodal_sentiment   = counts.avg_score,
            updated_at                 = NOW()
        FROM (
            SELECT
                COUNT(*) FILTER (WHERE sentiment_label='positive') AS positive,
                COUNT(*) FILTER (WHERE sentiment_label='neutral')  AS neutral,
                COUNT(*) FILTER (WHERE sentiment_label='negative') AS negative,
                AVG(combined_sentiment_score)                      AS avg_score
            FROM youtube_comments
            WHERE job_id = $1
              AND sentiment_label IS NOT NULL
        ) AS counts
        WHERE aj.id = $1
        """,
        job_id,
    )
