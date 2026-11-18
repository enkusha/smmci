# app/middleware/workspace_access.py
from __future__ import annotations

from uuid import UUID

from fastapi import Depends, HTTPException, Path, status

from app.middleware.auth import get_current_user_id
from app.services.workspace_repository import get_member_role


async def _get_workspace_role(
    workspace_id: UUID = Path(...),
    user_id: UUID = Depends(get_current_user_id),
) -> str:
    role = await get_member_role(workspace_id, user_id)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this workspace.",
        )
    return role


async def require_viewer(role: str = Depends(_get_workspace_role)) -> None:
    """Allow any workspace member (viewer, editor, owner)."""
    pass


async def require_editor(role: str = Depends(_get_workspace_role)) -> None:
    """Require editor or owner role."""
    if role not in ("editor", "owner"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You need editor or owner access to perform this action.",
        )


async def require_owner(role: str = Depends(_get_workspace_role)) -> None:
    """Require owner role only."""
    if role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the workspace owner can perform this action.",
        )