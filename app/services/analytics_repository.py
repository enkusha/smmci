# app/services/analytics_repository.py
"""
All database read/write operations for dashboard and analytics endpoints.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from uuid import UUID

from app.db.pool import fetch, fetchrow
from app.services.analysis_pipeline.clustering import (
    extract_topic_candidates_from_text,
    normalise_topic_keyword,
)

logger = logging.getLogger(__name__)


ANALYTICS_WINDOWS = {
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
    "90d": timedelta(days=90),
}


def _analytics_filters(
    workspace_id: UUID,
    window: str = "7d",
    platform: str = "all",
) -> tuple[str, list]:
    args: list = [workspace_id]
    filters = ["s.workspace_id = $1"]

    interval = ANALYTICS_WINDOWS.get(window, ANALYTICS_WINDOWS["7d"])
    args.append(interval)
    filters.append(f"yc.created_at >= NOW() - ${len(args)}::INTERVAL")

    if platform != "all":
        args.append(platform)
        filters.append(f"s.platform = ${len(args)}")

    return " AND ".join(filters), args


def _topic_share(rows: list[dict], limit: int = 20) -> list[dict]:
    """
    Merge noisy/synonymous topic rows into clean display labels.
    """
    counts: dict[str, int] = {}
    for row in rows:
        label = normalise_topic_keyword(row.get("name"))
        if not label:
            continue
        counts[label] = counts.get(label, 0) + int(row["total_mentions"])

    total = sum(counts.values())
    result = []
    for name, mentions in sorted(counts.items(), key=lambda item: item[1], reverse=True)[:limit]:
        share = round((mentions / total) * 100, 1) if total > 0 else 0.0
        result.append({
            "name": name,
            "share": share,
            "mentions": mentions,
        })

    return result


# ── Dashboard Snapshot ───────────────────────────────────────────────────────

async def get_total_mentions(workspace_id: UUID) -> int:
    """
    Count total comments across all sources in a workspace.
    Joins through posts to get source->workspace relationship.
    """
    row = await fetchrow(
        """
        SELECT COUNT(yc.id) AS total
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id
            AND p.platform_post_id = aj.target_id
        JOIN sources s ON s.id = p.source_id
        WHERE s.workspace_id = $1
        """,
        workspace_id,
    )
    return int(row["total"]) if row else 0


async def get_sentiment_breakdown(workspace_id: UUID) -> dict:
    """
    Count labeled sentiment classes for analyzed comments in a workspace.
    """
    row = await fetchrow(
        """
        SELECT
            COALESCE(SUM(CASE WHEN yc.sentiment_label = 'positive' THEN 1 ELSE 0 END), 0) AS positive,
            COALESCE(SUM(CASE WHEN yc.sentiment_label = 'neutral' THEN 1 ELSE 0 END), 0) AS neutral,
            COALESCE(SUM(CASE WHEN yc.sentiment_label = 'negative' THEN 1 ELSE 0 END), 0) AS negative,
            COUNT(yc.id) FILTER (
                WHERE yc.sentiment_label IN ('positive', 'neutral', 'negative')
            ) AS total
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id
            AND p.platform_post_id = aj.target_id
        JOIN sources s ON s.id = p.source_id
        WHERE s.workspace_id = $1
        """,
        workspace_id,
    )
    return dict(row) if row else {"positive": 0, "neutral": 0, "negative": 0, "total": 0}


async def get_unique_commenters(workspace_id: UUID) -> int:
    """
    Count unique author_channel_id values to calculate engagement.
    """
    row = await fetchrow(
        """
        SELECT COUNT(DISTINCT yc.author_channel_id) AS unique_commenters
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id
            AND p.platform_post_id = aj.target_id
        JOIN sources s ON s.id = p.source_id
        WHERE s.workspace_id = $1
          AND yc.author_channel_id IS NOT NULL
        """,
        workspace_id,
    )
    return int(row["unique_commenters"]) if row else 0


async def get_weekly_trend(workspace_id: UUID, days: int = 7) -> list[float]:
    """
    Get comment counts per day for the last N days, normalized to % of max.
    Returns a list of 7 values (Mon-Sun) representing % of max activity.
    """
    rows = await fetch(
        """
        WITH daily_counts AS (
            SELECT
                EXTRACT(DOW FROM yc.created_at) AS day_of_week,
                COUNT(yc.id) AS cnt
            FROM youtube_comments yc
            JOIN analysis_jobs aj ON aj.id = yc.job_id
            JOIN posts p ON p.source_id = aj.source_id
                AND p.platform_post_id = aj.target_id
            JOIN sources s ON s.id = p.source_id
            WHERE s.workspace_id = $1
              AND yc.created_at >= NOW() - INTERVAL '7 days'
            GROUP BY EXTRACT(DOW FROM yc.created_at)
        )
        SELECT day_of_week, cnt
        FROM daily_counts
        ORDER BY day_of_week
        """,
        workspace_id,
    )

    # Build a dict of day -> count
    counts: dict[int, int] = {}
    for r in rows:
        counts[int(r["day_of_week"])] = int(r["cnt"])

    # PostgreSQL EXTRACT(DOW): 0=Sunday, 1=Monday, ..., 6=Saturday
    # Map to Mon=0, Tue=1, ..., Sun=6
    max_count = max(counts.values()) if counts else 1
    result = []
    for dow in range(1, 8):  # Monday to Sunday
        count = counts.get(dow, 0)
        pct = round((count / max_count) * 100, 1) if max_count > 0 else 0.0
        result.append(pct)

    return result


# ── Analytics Data ────────────────────────────────────────────────────────────

async def get_topics_for_workspace(
    workspace_id: UUID,
    window: str = "7d",
    platform: str = "all",
) -> list[dict]:
    """
    Aggregate real discussion topics for a workspace.

    Aspect summaries are preferred when they exist because they are curated
    brand dimensions. If they are empty, fall back to topics extracted from
    analysed comments. Do not synthesize sentiment labels here; sentiment has
    its own chart and should not masquerade as a discussion driver.

    Returns list of {name, share, mentions}.
    """
    where_sql, args = _analytics_filters(workspace_id, window, platform)
    aspect_filters = ["asm.workspace_id = $1"]
    aspect_args: list = [workspace_id]
    if platform != "all":
        aspect_args.append(platform)
        aspect_filters.append(f"s.platform = ${len(aspect_args)}")

    rows = await fetch(
        """
        SELECT
            a.name,
            COALESCE(SUM(asm.total_mentions), 0) AS total_mentions
        FROM aspect_summaries asm
        JOIN aspects a ON a.id = asm.aspect_id
        JOIN sources s ON s.id = asm.source_id
        WHERE """ + " AND ".join(aspect_filters) + """
        GROUP BY a.id, a.name
        HAVING COALESCE(SUM(asm.total_mentions), 0) > 0
        ORDER BY total_mentions DESC
        LIMIT 20
        """,
        *aspect_args,
    )

    if not rows:
        rows = await fetch(
            """
            SELECT
                LOWER(TRIM(topic)) AS name,
                COUNT(*) AS total_mentions
            FROM youtube_comments yc
            JOIN analysis_jobs aj ON aj.id = yc.job_id
            JOIN sources s ON s.id = aj.source_id
            CROSS JOIN LATERAL unnest(COALESCE(yc.topics, ARRAY[]::TEXT[])) AS topic
            WHERE """ + where_sql + """
              AND TRIM(topic) <> ''
            GROUP BY LOWER(TRIM(topic))
            ORDER BY total_mentions DESC
            LIMIT 20
            """,
            *args,
        )
        if not rows:
            text_rows = await fetch(
                """
                SELECT yc.text_original AS text
                FROM youtube_comments yc
                JOIN analysis_jobs aj ON aj.id = yc.job_id
                JOIN sources s ON s.id = aj.source_id
                WHERE """ + where_sql + """
                  AND yc.text_original IS NOT NULL
                  AND TRIM(yc.text_original) <> ''
                ORDER BY yc.created_at DESC
                LIMIT 500
                """,
                *args,
            )
            text_counts: dict[str, int] = {}
            for text_row in text_rows:
                for topic in extract_topic_candidates_from_text(text_row["text"], limit=3):
                    text_counts[topic] = text_counts.get(topic, 0) + 1

            rows = [
                {"name": name, "total_mentions": total}
                for name, total in sorted(text_counts.items(), key=lambda item: item[1], reverse=True)
            ][:20]
            if not rows:
                return []

    return _topic_share(rows)


async def get_sentiment_counts(
    workspace_id: UUID,
    window: str = "7d",
    platform: str = "all",
) -> dict:
    """
    Get sentiment label counts for a workspace.
    """
    where_sql, args = _analytics_filters(workspace_id, window, platform)
    row = await fetchrow(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN yc.sentiment_label = 'positive' THEN 1 ELSE 0 END), 0) AS positive,
            COALESCE(SUM(CASE WHEN yc.sentiment_label = 'neutral' THEN 1 ELSE 0 END), 0) AS neutral,
            COALESCE(SUM(CASE WHEN yc.sentiment_label = 'negative' THEN 1 ELSE 0 END), 0) AS negative,
            COUNT(yc.id) FILTER (
                WHERE yc.sentiment_label IN ('positive', 'neutral', 'negative')
            ) AS total
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id
            AND p.platform_post_id = aj.target_id
        JOIN sources s ON s.id = p.source_id
        WHERE {where_sql}
        """,
        *args,
    )
    return dict(row) if row else {"positive": 0, "neutral": 0, "negative": 0, "total": 0}


async def get_analytics_weekly_trend(
    workspace_id: UUID,
    window: str = "7d",
    platform: str = "all",
) -> list[dict]:
    """
    Get daily comment counts for the last 7 days with labels.
    Returns list of {label: "Mon", value: 72}.
    """
    days = 1 if window == "24h" else int(window.removesuffix("d"))
    args: list = [workspace_id]
    source_filters = ["s.workspace_id = $1"]
    if platform != "all":
        args.append(platform)
        source_filters.append(f"s.platform = ${len(args)}")
    source_where = " AND ".join(source_filters)
    label_format = "Dy" if days <= 7 else "Mon DD"

    rows = await fetch(
        f"""
        WITH days AS (
            SELECT generate_series(
                (NOW()::date - ({max(days - 1, 0)} * INTERVAL '1 day'))::date,
                NOW()::date,
                '1 day'::interval
            )::date AS day
        ),
        daily AS (
            SELECT
                d.day,
                COUNT(yc.id) AS cnt
            FROM days d
            LEFT JOIN youtube_comments yc ON DATE(yc.created_at) = d.day
                AND yc.job_id IN (
                    SELECT aj.id
                    FROM analysis_jobs aj
                    JOIN sources s ON s.id = aj.source_id
                    WHERE {source_where}
                )
            GROUP BY d.day
        )
        SELECT
            TO_CHAR(day, '{label_format}') AS label,
            cnt AS value
        FROM daily
        ORDER BY day
        """,
        *args,
    )

    result = []
    for r in rows:
        result.append({
            "label": str(r["label"]).strip(),
            "value": int(r["value"]) if r["value"] else 0,
        })

    return result
