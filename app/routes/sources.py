# app/routes/sources.py
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.db.pool import execute, fetch
from app.middleware.auth import CurrentUser
from app.models.workspace_schemas import SourceOut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sources", tags=["Sources"])


@router.get("", response_model=list[SourceOut], summary="List all sources for current user")
async def list_all_sources(user_id: UUID = CurrentUser) -> list[SourceOut]:
    """
    List all sources across all workspaces the user has access to.
    """
    rows = await fetch(
        """
        SELECT s.*
        FROM sources s
        JOIN workspaces w ON w.id = s.workspace_id
        LEFT JOIN workspace_members wm ON wm.workspace_id = w.id
        WHERE w.owner_id = $1 OR wm.user_id = $1
        ORDER BY s.created_at DESC
        """,
        user_id,
    )
    return [SourceOut.model_validate(dict(r)) for r in rows]


@router.get("/{source_id}", response_model=SourceOut, summary="Get a source by ID")
async def get_source(
    source_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
) -> SourceOut:
    """Get a single source if user has access to it."""
    row = await fetch(
        """
        SELECT s.*
        FROM sources s
        JOIN workspaces w ON w.id = s.workspace_id
        LEFT JOIN workspace_members wm ON wm.workspace_id = w.id
        WHERE s.id = $1 AND (w.owner_id = $2 OR wm.user_id = $2)
        """,
        source_id, user_id,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Source not found.")
    return SourceOut.model_validate(dict(row[0]))


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a source")
async def delete_source(
    source_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
):
    """Delete a source if user owns the workspace."""
    row = await fetch(
        """
        SELECT s.id FROM sources s
        JOIN workspaces w ON w.id = s.workspace_id
        WHERE s.id = $1 AND w.owner_id = $2
        """,
        source_id, user_id,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Source not found or not authorized.")
    await execute("DELETE FROM sources WHERE id = $1", source_id)