# app/services/admin_repository.py
"""
Queries for the platform admin dashboard.

The admin sees account and system metadata only. Workspace content
(comments, analysis results, alerts) is deliberately not exposed here.
"""
from __future__ import annotations

import json
from uuid import UUID

from app.db.pool import execute, fetch, fetchrow, transaction

# YouTube Data API quota resets at midnight US/Pacific.
_PACIFIC_MIDNIGHT = "(date_trunc('day', NOW() AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'America/Los_Angeles')"


async def get_overview() -> dict:
    users = await fetchrow(
        """
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE is_active) AS active,
               COUNT(*) FILTER (WHERE NOT is_active) AS deactivated,
               COUNT(*) FILTER (WHERE is_verified) AS verified,
               COUNT(*) FILTER (WHERE is_admin AND is_active) AS admins,
               COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '7 days') AS new_7d
        FROM users
        """
    )
    content = await fetchrow(
        """
        SELECT (SELECT COUNT(*) FROM workspaces) AS workspaces,
               (SELECT COUNT(*) FROM sources) AS sources,
               (SELECT COUNT(*) FROM sources WHERE status = 'active') AS sources_active,
               (SELECT COUNT(*) FROM sources WHERE status = 'error') AS sources_error,
               (SELECT COUNT(*) FROM posts) AS videos,
               (SELECT COUNT(*) FROM youtube_comments) AS comments,
               (SELECT COUNT(*) FROM youtube_comments WHERE created_at >= NOW() - INTERVAL '24 hours') AS comments_24h
        """
    )
    ingestion = await fetchrow(
        f"""
        SELECT COALESCE(SUM(quota_units_used) FILTER (WHERE created_at >= {_PACIFIC_MIDNIGHT}), 0) AS quota_today,
               COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '24 hours') AS jobs_24h,
               COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '24 hours' AND status = 'failed') AS failed_24h
        FROM ingestion_job_log
        """
    )
    analysis = await fetchrow(
        """
        SELECT COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '24 hours') AS runs_24h,
               COUNT(*) FILTER (WHERE created_at >= NOW() - INTERVAL '24 hours' AND status = 'failed') AS failed_24h,
               COUNT(*) FILTER (WHERE status IN ('queued', 'running', 'pending')) AS in_progress
        FROM analysis_worker_runs
        """
    )
    failures = await fetch(
        """
        (SELECT 'ingestion' AS kind, error_code AS code, error_message AS message, created_at
           FROM ingestion_job_log WHERE status = 'failed')
        UNION ALL
        (SELECT 'analysis' AS kind, NULL AS code, error_message AS message, created_at
           FROM analysis_worker_runs WHERE status = 'failed')
        ORDER BY created_at DESC
        LIMIT 5
        """
    )
    return {
        "users": dict(users),
        "content": dict(content),
        "ingestion": dict(ingestion),
        "analysis": dict(analysis),
        "recent_failures": [dict(r) for r in failures],
    }


_USER_FILTERS = {
    "all": "TRUE",
    "active": "u.is_active",
    "deactivated": "NOT u.is_active",
    "unverified": "NOT u.is_verified",
    "admins": "u.is_admin",
}


async def list_users(search: str, status: str, limit: int, offset: int) -> tuple[list[dict], int]:
    where = _USER_FILTERS.get(status, "TRUE")
    args: list = []
    if search:
        args.append(f"%{search.lower()}%")
        where += f" AND (lower(u.email) LIKE ${len(args)} OR lower(COALESCE(u.display_name, '')) LIKE ${len(args)})"

    total_row = await fetchrow(f"SELECT COUNT(*) AS n FROM users u WHERE {where}", *args)
    rows = await fetch(
        f"""
        SELECT u.id, u.email, u.display_name, u.is_active, u.is_verified, u.is_admin, u.created_at,
               (SELECT COUNT(*) FROM workspace_members m WHERE m.user_id = u.id) AS workspace_count,
               (SELECT COUNT(*) FROM workspaces w WHERE w.owner_id = u.id) AS owned_workspace_count
        FROM users u
        WHERE {where}
        ORDER BY u.created_at DESC
        LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}
        """,
        *args, limit, offset,
    )
    return [dict(r) for r in rows], int(total_row["n"])


async def get_user(user_id: UUID) -> dict | None:
    row = await fetchrow(
        """
        SELECT u.id, u.email, u.display_name, u.is_active, u.is_verified, u.is_admin, u.created_at,
               (SELECT COUNT(*) FROM workspace_members m WHERE m.user_id = u.id) AS workspace_count,
               (SELECT COUNT(*) FROM workspaces w WHERE w.owner_id = u.id) AS owned_workspace_count
        FROM users u WHERE u.id = $1
        """,
        user_id,
    )
    return dict(row) if row else None


async def count_active_admins() -> int:
    row = await fetchrow("SELECT COUNT(*) AS n FROM users WHERE is_admin AND is_active")
    return int(row["n"])


async def set_user_flag(user_id: UUID, column: str, value: bool) -> None:
    if column not in {"is_active", "is_verified", "is_admin"}:
        raise ValueError(f"unsupported column {column}")
    await execute(f"UPDATE users SET {column} = $1, updated_at = NOW() WHERE id = $2", value, user_id)


async def delete_user(user_id: UUID) -> int:
    """
    Delete a user and the workspaces they own (with all workspace data).
    Membership in other people's workspaces is removed; sources they added
    there stay, with added_by set to NULL. Returns the number of workspaces deleted.
    """
    async with transaction() as conn:
        deleted = await conn.fetch("DELETE FROM workspaces WHERE owner_id = $1 RETURNING id", user_id)
        await conn.execute("DELETE FROM users WHERE id = $1", user_id)
    return len(deleted)


async def write_audit(
    *, admin_id: UUID, admin_email: str, action: str,
    target_user_id: UUID | None = None, target_email: str | None = None, details: dict | None = None,
) -> None:
    await execute(
        """
        INSERT INTO admin_audit_log (admin_id, admin_email, action, target_user_id, target_email, details)
        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
        """,
        admin_id, admin_email, action, target_user_id, target_email, json.dumps(details or {}, default=str),
    )


async def list_audit(limit: int) -> list[dict]:
    rows = await fetch(
        """
        SELECT id, admin_email, action, target_email, details, created_at
        FROM admin_audit_log ORDER BY created_at DESC LIMIT $1
        """,
        limit,
    )
    out = []
    for r in rows:
        d = dict(r)
        if isinstance(d["details"], str):
            d["details"] = json.loads(d["details"])
        out.append(d)
    return out
