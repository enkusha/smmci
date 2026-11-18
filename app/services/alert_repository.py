# app/services/alert_repository.py
"""
All database read/write operations for alerts.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import UUID

from app.db.pool import execute, fetch, fetchrow

logger = logging.getLogger(__name__)


async def create_alert(
    workspace_id: UUID,
    title: str,
    message: str | None = None,
    detail: str | None = None,
    severity: str = "low",
    source_id: UUID | None = None,
) -> dict:
    """Create a new alert for a workspace."""
    row = await fetchrow(
        """
        INSERT INTO alerts (workspace_id, source_id, title, message, detail, severity)
        VALUES ($1, $2, $3, $4, $5, $6)
        RETURNING *
        """,
        workspace_id, source_id, title, message, detail, severity,
    )
    return dict(row)


async def create_alert_if_not_open(
    workspace_id: UUID,
    title: str,
    message: str | None = None,
    detail: str | None = None,
    severity: str = "low",
    source_id: UUID | None = None,
) -> dict | None:
    """
    Create an alert unless a matching unresolved one already exists.
    """
    row = await fetchrow(
        """
        WITH existing AS (
            SELECT id
            FROM alerts
            WHERE workspace_id = $1
              AND (($2::UUID IS NULL AND source_id IS NULL) OR source_id = $2)
              AND title = $3
              AND status IN ('new', 'acknowledged')
            LIMIT 1
        ),
        inserted AS (
            INSERT INTO alerts (
                workspace_id,
                source_id,
                title,
                message,
                detail,
                severity
            )
            SELECT $1, $2, $3, $4, $5, $6
            WHERE NOT EXISTS (SELECT 1 FROM existing)
            RETURNING *
        )
        SELECT * FROM inserted
        """,
        workspace_id,
        source_id,
        title,
        message,
        detail,
        severity,
    )
    return dict(row) if row else None


async def resolve_open_alerts_for_condition(
    workspace_id: UUID,
    title: str,
    source_id: UUID | None = None,
) -> int:
    """Resolve matching open alerts when their triggering condition is healthy again."""
    result = await execute(
        """
        UPDATE alerts
        SET status = 'resolved',
            acknowledged_at = COALESCE(acknowledged_at, NOW())
        WHERE workspace_id = $1
          AND (($2::UUID IS NULL AND source_id IS NULL) OR source_id = $2)
          AND title = $3
          AND status IN ('new', 'acknowledged')
        """,
        workspace_id,
        source_id,
        title,
    )
    return int(result.split()[-1]) if result else 0


async def get_alerts_for_workspace(
    workspace_id: UUID,
    status: str | None = None,
    limit: int = 100,
) -> list[dict]:
    """
    Return all alerts for a workspace, optionally filtered by status.
    Joins with sources to include channel_name.
    """
    query = """
        SELECT
            a.id, a.workspace_id, a.title, a.message, a.detail,
            a.severity, a.status, a.created_at,
            a.acknowledged_at,
            s.channel_name AS source
        FROM alerts a
        LEFT JOIN sources s ON s.id = a.source_id
        WHERE a.workspace_id = $1
    """
    params: list = [workspace_id]

    if status:
        query += " AND a.status = $2"
        params.append(status)

    query += " ORDER BY a.created_at DESC LIMIT $" + str(len(params) + 1)
    params.append(limit)

    rows = await fetch(query, *params)
    return [dict(r) for r in rows]


async def get_alert_by_id(alert_id: UUID) -> dict | None:
    """Fetch a single alert by its ID."""
    row = await fetchrow(
        """
        SELECT
            a.*,
            s.channel_name AS source
        FROM alerts a
        LEFT JOIN sources s ON s.id = a.source_id
        WHERE a.id = $1
        """,
        alert_id,
    )
    return dict(row) if row else None


async def acknowledge_alert(alert_id: UUID, user_id: UUID) -> dict | None:
    """Mark an alert as acknowledged by a user."""
    row = await fetchrow(
        """
        WITH updated AS (
            UPDATE alerts
            SET status = 'acknowledged',
                acknowledged_at = NOW(),
                acknowledged_by = $2
            WHERE id = $1
            RETURNING *
        )
        SELECT
            updated.id,
            updated.workspace_id,
            updated.title,
            updated.message,
            updated.detail,
            updated.severity,
            updated.status,
            updated.created_at,
            updated.acknowledged_at,
            s.channel_name AS source
        FROM updated
        LEFT JOIN sources s ON s.id = updated.source_id
        """,
        alert_id, user_id,
    )
    return dict(row) if row else None


async def resolve_alert(alert_id: UUID, user_id: UUID) -> dict | None:
    """Mark an alert as resolved by a user."""
    row = await fetchrow(
        """
        WITH updated AS (
            UPDATE alerts
            SET status = 'resolved',
                acknowledged_at = COALESCE(acknowledged_at, NOW()),
                acknowledged_by = COALESCE(acknowledged_by, $2)
            WHERE id = $1
            RETURNING *
        )
        SELECT
            updated.id,
            updated.workspace_id,
            updated.title,
            updated.message,
            updated.detail,
            updated.severity,
            updated.status,
            updated.created_at,
            updated.acknowledged_at,
            s.channel_name AS source
        FROM updated
        LEFT JOIN sources s ON s.id = updated.source_id
        """,
        alert_id, user_id,
    )
    return dict(row) if row else None


async def count_new_alerts(workspace_id: UUID) -> int:
    """Return the count of new (unacknowledged) alerts for a workspace."""
    row = await fetchrow(
        "SELECT COUNT(*) AS cnt FROM alerts WHERE workspace_id = $1 AND status = 'new'",
        workspace_id,
    )
    return int(row["cnt"]) if row else 0
