# app/services/workspace_repository.py
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.db.pool import execute, fetch, fetchrow, transaction

logger = logging.getLogger(__name__)


# ── Workspaces ────────────────────────────────────────────────────────────────

async def create_workspace(owner_id: UUID, name: str, description: str | None) -> dict:
    """Create a workspace and add the owner as a member with role='owner'."""
    async with transaction() as conn:
        ws = await conn.fetchrow(
            """
            INSERT INTO workspaces (owner_id, name, description)
            VALUES ($1, $2, $3)
            RETURNING *
            """,
            owner_id, name, description,
        )
        await conn.execute(
            """
            INSERT INTO workspace_members (workspace_id, user_id, role, invited_by)
            VALUES ($1, $2, 'owner', $2)
            """,
            ws["id"], owner_id,
        )
    return dict(ws)


async def get_workspace(workspace_id: UUID) -> dict | None:
    row = await fetchrow(
        "SELECT * FROM workspaces WHERE id = $1 AND is_active = TRUE",
        workspace_id,
    )
    return dict(row) if row else None


async def get_workspaces_for_user(user_id: UUID) -> list[dict]:
    """Return all workspaces the user belongs to, with their role."""
    rows = await fetch(
        """
        SELECT w.*, wm.role
        FROM workspaces w
        JOIN workspace_members wm ON wm.workspace_id = w.id
        WHERE wm.user_id = $1 AND w.is_active = TRUE
        ORDER BY w.created_at DESC
        """,
        user_id,
    )
    return [dict(r) for r in rows]


async def update_workspace(workspace_id: UUID, name: str | None, description: str | None) -> dict | None:
    row = await fetchrow(
        """
        UPDATE workspaces
        SET
          name        = COALESCE($1, name),
          description = COALESCE($2, description)
        WHERE id = $3 AND is_active = TRUE
        RETURNING *
        """,
        name, description, workspace_id,
    )
    return dict(row) if row else None


async def delete_workspace(workspace_id: UUID) -> bool:
    async with transaction() as conn:
        await conn.execute(
            "DELETE FROM analysis_worker_runs WHERE workspace_id = $1",
            workspace_id,
        )
        result = await conn.execute(
            "DELETE FROM workspaces WHERE id = $1",
            workspace_id,
        )
    return result == "DELETE 1"


async def get_alert_settings(workspace_id: UUID) -> dict:
    row = await fetchrow(
        """
        INSERT INTO workspace_alert_settings (workspace_id)
        VALUES ($1)
        ON CONFLICT (workspace_id) DO UPDATE SET workspace_id = EXCLUDED.workspace_id
        RETURNING *
        """,
        workspace_id,
    )
    return dict(row)


async def update_alert_settings(
    workspace_id: UUID,
    negative_sentiment_pct: float | None,
    low_average_sentiment_score: float | None,
    spam_pct: float | None,
    min_comments: int | None,
) -> dict:
    await execute(
        """
        INSERT INTO workspace_alert_settings (workspace_id)
        VALUES ($1)
        ON CONFLICT (workspace_id) DO NOTHING
        """,
        workspace_id,
    )
    row = await fetchrow(
        """
        UPDATE workspace_alert_settings
        SET
            negative_sentiment_pct = COALESCE($2, negative_sentiment_pct),
            low_average_sentiment_score = COALESCE($3, low_average_sentiment_score),
            spam_pct = COALESCE($4, spam_pct),
            min_comments = COALESCE($5, min_comments)
        WHERE workspace_id = $1
        RETURNING *
        """,
        workspace_id,
        negative_sentiment_pct,
        low_average_sentiment_score,
        spam_pct,
        min_comments,
    )
    return dict(row)


async def get_brand_profile(workspace_id: UUID) -> dict:
    account = await fetchrow(
        """
        SELECT
            sa.id, sa.user_id, sa.platform, sa.platform_user_id, sa.platform_username,
            sa.platform_email, sa.avatar_url, sa.token_type, sa.scope, sa.expires_at,
            sa.is_active, sa.connected_at, sa.last_refreshed_at, sa.disconnected_at,
            sa.created_at, sa.updated_at
        FROM workspaces w
        LEFT JOIN social_accounts sa ON sa.id = w.primary_social_account_id
        WHERE w.id = $1 AND w.is_active = TRUE
        """,
        workspace_id,
    )
    aliases = await fetch(
        """
        SELECT id, workspace_id, alias, created_at
        FROM workspace_brand_aliases
        WHERE workspace_id = $1
        ORDER BY created_at DESC
        """,
        workspace_id,
    )
    return {
        "workspace_id": workspace_id,
        "primary_social_account": dict(account) if account and account["id"] else None,
        "aliases": [dict(row) for row in aliases],
    }


async def set_brand_social_account(
    workspace_id: UUID,
    user_id: UUID,
    account_id: UUID | None,
) -> dict:
    if account_id is None:
        await execute(
            "UPDATE workspaces SET primary_social_account_id = NULL WHERE id = $1",
            workspace_id,
        )
        return await get_brand_profile(workspace_id)

    account = await fetchrow(
        """
        SELECT
            id, platform, platform_user_id, platform_username, avatar_url
        FROM social_accounts
        WHERE id = $1 AND user_id = $2 AND platform = 'youtube' AND is_active = TRUE
        """,
        account_id,
        user_id,
    )
    if not account:
        raise ValueError("Connected YouTube account not found.")

    channel_url = f"https://www.youtube.com/channel/{account['platform_user_id']}"
    async with transaction() as conn:
        await conn.execute(
            """
            UPDATE workspaces
            SET primary_social_account_id = $2
            WHERE id = $1 AND is_active = TRUE
            """,
            workspace_id,
            account_id,
        )
        await conn.fetchrow(
            """
            INSERT INTO sources (
                workspace_id,
                added_by,
                platform,
                platform_channel_id,
                channel_url,
                channel_name,
                channel_thumbnail,
                status,
                status_reason,
                next_ingest_at
            )
            VALUES ($1, $2, 'youtube', $3, $4, $5, $6, 'active', NULL, NOW())
            ON CONFLICT (workspace_id, platform, platform_channel_id) DO UPDATE SET
                channel_name = EXCLUDED.channel_name,
                channel_thumbnail = EXCLUDED.channel_thumbnail,
                status = 'active',
                status_reason = NULL
            RETURNING id
            """,
            workspace_id,
            user_id,
            account["platform_user_id"],
            channel_url,
            account["platform_username"],
            account["avatar_url"],
        )

    return await get_brand_profile(workspace_id)


async def create_brand_alias(workspace_id: UUID, alias: str) -> dict:
    row = await fetchrow(
        """
        INSERT INTO workspace_brand_aliases (workspace_id, alias)
        VALUES ($1, $2)
        ON CONFLICT (workspace_id, lower(trim(alias))) DO UPDATE SET alias = EXCLUDED.alias
        RETURNING id, workspace_id, alias, created_at
        """,
        workspace_id,
        alias,
    )
    return dict(row)


async def update_brand_alias(workspace_id: UUID, alias_id: UUID, alias: str) -> dict | None:
    row = await fetchrow(
        """
        UPDATE workspace_brand_aliases
        SET alias = $3
        WHERE workspace_id = $1 AND id = $2
        RETURNING id, workspace_id, alias, created_at
        """,
        workspace_id,
        alias_id,
        alias,
    )
    return dict(row) if row else None


async def delete_brand_alias(workspace_id: UUID, alias_id: UUID) -> bool:
    result = await execute(
        "DELETE FROM workspace_brand_aliases WHERE workspace_id = $1 AND id = $2",
        workspace_id,
        alias_id,
    )
    return result == "DELETE 1"


async def get_member_role(workspace_id: UUID, user_id: UUID) -> str | None:
    row = await fetchrow(
        "SELECT role FROM workspace_members WHERE workspace_id = $1 AND user_id = $2",
        workspace_id, user_id,
    )
    return row["role"] if row else None


# ── Members ───────────────────────────────────────────────────────────────────

async def add_member(
    workspace_id: UUID, user_id: UUID, role: str, invited_by: UUID
) -> dict:
    row = await fetchrow(
        """
        INSERT INTO workspace_members (workspace_id, user_id, role, invited_by)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (workspace_id, user_id) DO UPDATE SET role = EXCLUDED.role
        RETURNING *
        """,
        workspace_id, user_id, role, invited_by,
    )
    return dict(row)


async def remove_member(workspace_id: UUID, user_id: UUID) -> bool:
    result = await execute(
        "DELETE FROM workspace_members WHERE workspace_id = $1 AND user_id = $2",
        workspace_id, user_id,
    )
    return result == "DELETE 1"


async def get_members(workspace_id: UUID) -> list[dict]:
    rows = await fetch(
        """
        SELECT
            wm.user_id, wm.role, wm.joined_at,
            u.email, u.display_name
        FROM workspace_members wm
        JOIN users u ON u.id = wm.user_id
        WHERE wm.workspace_id = $1
        ORDER BY wm.joined_at ASC
        """,
        workspace_id,
    )
    return [dict(r) for r in rows]


# ── Sources ───────────────────────────────────────────────────────────────────

async def create_source(
    workspace_id: UUID,
    added_by: UUID,
    platform: str,
    channel_url: str,
    ingest_interval_hours: int,
    max_videos_per_run: int,
    max_comments_per_video: int,
    source_type: str = "channel",
    platform_video_id: str | None = None,
) -> dict:
    row = await fetchrow(
        """
        INSERT INTO sources (
            workspace_id, added_by, platform, channel_url,
            ingest_interval_hours, max_videos_per_run, max_comments_per_video,
            status, source_type, platform_video_id
        ) VALUES ($1, $2, $3, $4, $5, $6, $7, 'pending_validation', $8, $9)
        RETURNING *
        """,
        workspace_id, added_by, platform, channel_url,
        ingest_interval_hours, max_videos_per_run, max_comments_per_video,
        source_type, platform_video_id,
    )
    return dict(row)


async def get_video_source(workspace_id: UUID, platform: str, video_id: str) -> dict | None:
    row = await fetchrow(
        """
        SELECT * FROM sources
        WHERE workspace_id = $1 AND platform = $2 AND source_type = 'video' AND platform_video_id = $3
        """,
        workspace_id, platform, video_id,
    )
    return dict(row) if row else None


async def update_video_source_resolved(
    source_id: UUID,
    channel_id: str,
    channel_name: str | None,
    video_title: str | None,
    thumbnail: str | None,
) -> None:
    """Called after a video link is resolved. Ingestion starts right away."""
    await execute(
        """
        UPDATE sources SET
            platform_channel_id = $1,
            channel_name        = $2,
            video_title         = $3,
            channel_thumbnail   = $4,
            status              = 'active',
            status_reason       = NULL,
            next_ingest_at      = NOW()
        WHERE id = $5
        """,
        channel_id, channel_name, video_title, thumbnail, source_id,
    )


async def update_source_resolved(
    source_id: UUID,
    platform_channel_id: str,
    channel_name: str | None,
    channel_thumbnail: str | None,
) -> None:
    """Called after channel URL is resolved to a real channel ID."""
    next_ingest = datetime.now(tz=timezone.utc) + timedelta(minutes=5)
    await execute(
        """
        UPDATE sources SET
            platform_channel_id = $1,
            channel_name        = $2,
            channel_thumbnail   = $3,
            status              = 'active',
            status_reason       = NULL,
            next_ingest_at      = $4
        WHERE id = $5
        """,
        platform_channel_id, channel_name, channel_thumbnail, next_ingest, source_id,
    )


async def update_source_error(source_id: UUID, reason: str) -> None:
    await execute(
        "UPDATE sources SET status = 'error', status_reason = $1 WHERE id = $2",
        reason, source_id,
    )


async def get_source(source_id: UUID) -> dict | None:
    row = await fetchrow("SELECT * FROM sources WHERE id = $1", source_id)
    return dict(row) if row else None


async def get_sources_for_workspace(workspace_id: UUID) -> list[dict]:
    rows = await fetch(
        """
        SELECT
            s.*,
            COUNT(DISTINCT p.id) AS post_count,
            COUNT(DISTINCT yc.id) AS comment_count,
            (
                s.status = 'active'
                AND s.next_ingest_at IS NOT NULL
                AND s.next_ingest_at <= NOW()
            ) AS is_due
        FROM sources s
        LEFT JOIN posts p ON p.source_id = s.id
        LEFT JOIN analysis_jobs aj ON aj.source_id = s.id
        LEFT JOIN youtube_comments yc ON yc.job_id = aj.id
        WHERE s.workspace_id = $1
        GROUP BY s.id
        ORDER BY s.created_at DESC
        """,
        workspace_id,
    )
    return [dict(r) for r in rows]


async def get_sources_due_for_ingestion(limit: int = 100) -> list[dict]:
    """
    Return all active sources across all workspaces whose next_ingest_at has passed.
    Used by the scheduler — no user/workspace filter, global sweep.
    """
    rows = await fetch(
        """
        SELECT s.*, w.id AS workspace_id
        FROM sources s
        JOIN workspaces w ON w.id = s.workspace_id AND w.is_active = TRUE
        WHERE s.status = 'active'
          AND s.next_ingest_at <= NOW()
        ORDER BY s.next_ingest_at ASC
        LIMIT $1
        """,
        limit,
    )
    return [dict(r) for r in rows]


async def mark_source_ingested(source_id: UUID, interval_hours: int) -> None:
    next_at = datetime.now(tz=timezone.utc) + timedelta(hours=interval_hours)
    await execute(
        """
        UPDATE sources SET
            last_ingested_at = NOW(),
            next_ingest_at   = $1
        WHERE id = $2
        """,
        next_at, source_id,
    )


async def delete_source(source_id: UUID) -> bool:
    result = await execute("DELETE FROM sources WHERE id = $1", source_id)
    return result == "DELETE 1"


async def update_source_limits(
    source_id: UUID,
    max_videos_per_run: int | None,
    max_comments_per_video: int | None,
    ingest_interval_hours: int | None,
) -> dict | None:
    """Update the ingestion limits for a source. Only non-None fields are changed."""
    sets = []
    args: list = []

    if max_videos_per_run is not None:
        args.append(max_videos_per_run)
        sets.append(f"max_videos_per_run = ${len(args)}")
    if max_comments_per_video is not None:
        args.append(max_comments_per_video)
        sets.append(f"max_comments_per_video = ${len(args)}")
    if ingest_interval_hours is not None:
        args.append(ingest_interval_hours)
        sets.append(f"ingest_interval_hours = ${len(args)}")

    if not sets:
        return await get_source(source_id)

    args.append(source_id)
    row = await fetchrow(
        f"UPDATE sources SET {', '.join(sets)} WHERE id = ${len(args)} RETURNING *",
        *args,
    )
    return dict(row) if row else None


# ── Aspects ───────────────────────────────────────────────────────────────────

async def create_aspect(
    workspace_id: UUID, name: str, description: str | None, created_by: UUID
) -> dict:
    row = await fetchrow(
        """
        INSERT INTO aspects (workspace_id, name, description, created_by)
        VALUES ($1, $2, $3, $4)
        RETURNING *
        """,
        workspace_id, name, description, created_by,
    )
    return dict(row)


async def get_aspects_for_workspace(
    workspace_id: UUID, active_only: bool = True
) -> list[dict]:
    query = "SELECT * FROM aspects WHERE workspace_id = $1"
    if active_only:
        query += " AND is_active = TRUE"
    query += " ORDER BY name ASC"
    rows = await fetch(query, workspace_id)
    return [dict(r) for r in rows]


async def update_aspect(
    aspect_id: UUID,
    name: str | None,
    description: str | None,
    is_active: bool | None,
) -> dict | None:
    row = await fetchrow(
        """
        UPDATE aspects SET
            name        = COALESCE($1, name),
            description = COALESCE($2, description),
            is_active   = COALESCE($3, is_active)
        WHERE id = $4
        RETURNING *
        """,
        name, description, is_active, aspect_id,
    )
    return dict(row) if row else None


async def delete_aspect(aspect_id: UUID) -> bool:
    result = await execute("DELETE FROM aspects WHERE id = $1", aspect_id)
    return result == "DELETE 1"


# ── Aspect Summaries ──────────────────────────────────────────────────────────

async def upsert_aspect_summary(
    workspace_id: UUID,
    source_id: UUID,
    aspect_id: UUID,
    positive: int,
    neutral: int,
    negative: int,
    avg_score: float | None,
) -> None:
    total = positive + neutral + negative
    await execute(
        """
        INSERT INTO aspect_summaries
            (workspace_id, source_id, aspect_id,
             total_mentions, positive_count, neutral_count, negative_count,
             avg_score, last_computed_at)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW())
        ON CONFLICT (source_id, aspect_id) DO UPDATE SET
            total_mentions   = EXCLUDED.total_mentions,
            positive_count   = EXCLUDED.positive_count,
            neutral_count    = EXCLUDED.neutral_count,
            negative_count   = EXCLUDED.negative_count,
            avg_score        = EXCLUDED.avg_score,
            last_computed_at = NOW()
        """,
        workspace_id, source_id, aspect_id,
        total, positive, neutral, negative, avg_score,
    )


async def get_aspect_summaries_for_workspace(workspace_id: UUID) -> list[dict]:
    rows = await fetch(
        """
        SELECT
            asm.*,
            a.name  AS aspect_name,
            s.channel_name
        FROM aspect_summaries asm
        JOIN aspects a ON a.id = asm.aspect_id
        JOIN sources s ON s.id = asm.source_id
        WHERE asm.workspace_id = $1
        ORDER BY a.name, s.channel_name
        """,
        workspace_id,
    )
    return [dict(r) for r in rows]


# ── Alerts ───────────────────────────────────────────────────────────────────

async def count_active_alerts(workspace_id: UUID) -> int:
    """Return the count of unresolved alerts for a workspace."""
    row = await fetchrow(
        "SELECT COUNT(*) AS cnt FROM alerts WHERE workspace_id = $1 AND status != 'resolved'",
        workspace_id,
    )
    return int(row["cnt"]) if row else 0


# ── ABSA Narrative Summary ─────────────────────────────────────────────────────

async def upsert_absa_summary(
    source_id: UUID,
    workspace_id: UUID,
    summary: str,
    llm_model: str | None,
) -> dict:
    """Insert or update the ABSA narrative summary for a source.

    Uses INSERT … ON CONFLICT (source_id) DO UPDATE so that exactly one row
    exists per source after the call.  Returns the full persisted row as a dict.
    """
    row = await fetchrow(
        """
        INSERT INTO absa_summaries (source_id, workspace_id, summary, generated_at, llm_model)
        VALUES ($1, $2, $3, NOW(), $4)
        ON CONFLICT (source_id) DO UPDATE SET
            workspace_id = EXCLUDED.workspace_id,
            summary      = EXCLUDED.summary,
            generated_at = NOW(),
            llm_model    = EXCLUDED.llm_model
        RETURNING *
        """,
        source_id, workspace_id, summary, llm_model,
    )
    return dict(row)


async def get_absa_summary_for_source(source_id: UUID) -> dict | None:
    """Return the stored ABSA summary row for the given source, or None if absent."""
    row = await fetchrow(
        "SELECT * FROM absa_summaries WHERE source_id = $1",
        source_id,
    )
    return dict(row) if row else None


async def set_source_run_state(source_id: UUID, state: str, error: str | None = None) -> None:
    """Record the source's collection run state for progress tracking."""
    await execute(
        "UPDATE sources SET run_state = $1, run_state_at = NOW(), run_error = $2 WHERE id = $3",
        state, error, source_id,
    )
