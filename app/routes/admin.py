# app/routes/admin.py
"""
Platform administration (users.is_admin only).

Admins manage accounts and watch system health. They cannot read workspace
content (comments, analysis, alerts) through these endpoints, and they never
see or set user passwords — they can only trigger a reset email.

Safety rules:
  - an admin cannot deactivate, demote or delete their own account;
  - the last active admin cannot be removed or deactivated;
  - an admin must be demoted before the account can be deleted;
  - every action is written to admin_audit_log.
"""
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from app.middleware.auth import CurrentAdmin
from app.services import admin_repository as repo
from app.services.auth_repository import create_password_reset_token, get_user_by_id
from app.services.email import send_password_reset_email
from app.workers.analysis_worker_manager import analysis_worker_manager
from app.services.session_store import revoke_all_sessions

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin"])

YOUTUBE_DAILY_QUOTA = 10_000


async def _admin_email(admin_id: UUID) -> str:
    row = await get_user_by_id(admin_id)
    return row["email"] if row else "unknown"


async def _target(user_id: UUID) -> dict:
    user = await repo.get_user(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return user


def _not_self(admin_id: UUID, user_id: UUID, what: str) -> None:
    if admin_id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You cannot {what} your own account.",
        )


async def _not_last_admin(target: dict, what: str) -> None:
    if target["is_admin"] and target["is_active"] and await repo.count_active_admins() <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot {what} the last active administrator.",
        )


async def _audit(admin_id: UUID, action: str, target: dict | None = None, **details) -> None:
    await repo.write_audit(
        admin_id=admin_id,
        admin_email=await _admin_email(admin_id),
        action=action,
        target_user_id=target["id"] if target else None,
        target_email=target["email"] if target else None,
        details=details,
    )
    logger.info("[Admin] %s by %s on %s", action, admin_id, target["email"] if target else "-")


def _worker_running() -> bool:
    proc = analysis_worker_manager.process
    return proc is not None and proc.returncode is None


# ── Overview ──────────────────────────────────────────────────────────────────

@router.get("/overview", summary="Platform totals and system health")
async def overview(admin_id: UUID = CurrentAdmin) -> dict:
    data = await repo.get_overview()
    data["ingestion"]["quota_limit"] = YOUTUBE_DAILY_QUOTA
    data["analysis"]["worker_running"] = _worker_running()
    return data


# ── Users ─────────────────────────────────────────────────────────────────────

@router.get("/users", summary="List and search user accounts")
async def list_users(
    admin_id: UUID = CurrentAdmin,
    search: str = Query("", max_length=255),
    status_filter: str = Query("all", alias="status", pattern="^(all|active|deactivated|unverified|admins)$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    users, total = await repo.list_users(search.strip(), status_filter, limit, offset)
    return {"data": users, "total": total, "limit": limit, "offset": offset}


@router.post("/users/{user_id}/deactivate", summary="Deactivate an account (signs it out everywhere)")
async def deactivate(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    _not_self(admin_id, user_id, "deactivate")
    target = await _target(user_id)
    await _not_last_admin(target, "deactivate")
    if not target["is_active"]:
        return {"message": "Account is already deactivated."}
    await repo.set_user_flag(user_id, "is_active", False)
    ended = await revoke_all_sessions(user_id, "deactivated_by_admin")
    await _audit(admin_id, "deactivate_user", target, sessions_ended=ended)
    return {"message": f"{target['email']} has been deactivated."}


@router.post("/users/{user_id}/reactivate", summary="Reactivate an account")
async def reactivate(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    target = await _target(user_id)
    if target["is_active"]:
        return {"message": "Account is already active."}
    await repo.set_user_flag(user_id, "is_active", True)
    await _audit(admin_id, "reactivate_user", target)
    return {"message": f"{target['email']} has been reactivated."}


@router.post("/users/{user_id}/verify", summary="Mark an account's email as verified")
async def verify(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    target = await _target(user_id)
    if target["is_verified"]:
        return {"message": "Email is already verified."}
    await repo.set_user_flag(user_id, "is_verified", True)
    await _audit(admin_id, "verify_email", target)
    return {"message": f"{target['email']} is now verified."}


@router.post("/users/{user_id}/send-password-reset", summary="Email the user a password-reset link")
async def send_reset(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    target = await _target(user_id)
    if not target["is_active"]:
        raise HTTPException(status_code=400, detail="Reactivate the account before sending a reset link.")
    token = await create_password_reset_token(user_id)
    await send_password_reset_email(to=target["email"], token=token)
    await _audit(admin_id, "send_password_reset", target)
    return {"message": f"A password-reset link was sent to {target['email']}."}


@router.post("/users/{user_id}/make-admin", summary="Grant platform admin")
async def make_admin(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    target = await _target(user_id)
    if target["is_admin"]:
        return {"message": "User is already an administrator."}
    if not target["is_active"]:
        raise HTTPException(status_code=400, detail="Reactivate the account before granting admin.")
    await repo.set_user_flag(user_id, "is_admin", True)
    await _audit(admin_id, "grant_admin", target)
    return {"message": f"{target['email']} is now an administrator."}


@router.post("/users/{user_id}/remove-admin", summary="Revoke platform admin")
async def remove_admin(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    _not_self(admin_id, user_id, "remove admin rights from")
    target = await _target(user_id)
    if not target["is_admin"]:
        return {"message": "User is not an administrator."}
    await _not_last_admin(target, "remove")
    await repo.set_user_flag(user_id, "is_admin", False)
    await _audit(admin_id, "revoke_admin", target)
    return {"message": f"{target['email']} is no longer an administrator."}


@router.delete("/users/{user_id}", summary="Delete an account and the workspaces it owns")
async def delete_user(user_id: UUID, admin_id: UUID = CurrentAdmin) -> dict:
    _not_self(admin_id, user_id, "delete")
    target = await _target(user_id)
    if target["is_admin"]:
        raise HTTPException(status_code=400, detail="Remove admin rights before deleting this account.")
    workspaces_deleted = await repo.delete_user(user_id)
    await _audit(admin_id, "delete_user", target, workspaces_deleted=workspaces_deleted)
    return {
        "message": f"{target['email']} was deleted ({workspaces_deleted} owned workspace(s) removed).",
        "workspaces_deleted": workspaces_deleted,
    }


# ── Audit log ─────────────────────────────────────────────────────────────────

@router.get("/audit-log", summary="Recent admin actions")
async def audit_log(admin_id: UUID = CurrentAdmin, limit: int = Query(50, ge=1, le=200)) -> dict:
    return {"data": await repo.list_audit(limit)}
