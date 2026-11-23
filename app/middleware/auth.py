# app/middleware/auth.py
from __future__ import annotations

from uuid import UUID

from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.services.session_store import validate_session

_SIGNED_OUT = "Your session has ended. Please log in again."


async def get_current_user_id(request: Request) -> UUID:
    """
    FastAPI dependency: the authenticated user's ID from a server-side session.

    The cookie holds only a random token ("sid"). The session is rejected (and
    the cookie cleared) when its row is missing, revoked (logout, password
    change/reset, admin deactivation, "sign out other devices"), past its
    absolute lifetime or idle too long, or the account is deactivated/deleted.

    Raises:
        HTTPException 401: unauthenticated or ended session.
    """
    token = request.session.get("sid")
    if not token:
        if request.session:  # old cookie format (before server-side sessions)
            request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="You must be logged in to perform this action.",
        )

    state = await validate_session(token)
    if state is None:
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_SIGNED_OUT)

    if not state["is_active"]:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account is not available. Please contact the administrator.",
        )

    request.state.session_id = state["session_id"]
    request.state.is_admin = bool(state["is_admin"])
    request.state.is_verified = bool(state.get("is_verified", True))

    # With REQUIRE_EMAIL_VERIFICATION (the default), an unverified account can
    # only use its own account endpoints (/auth/...: me, logout, resend the
    # link, verify, sessions, passwords) until the e-mail link is opened.
    if (settings.require_email_verification and not request.state.is_verified
            and not request.url.path.startswith("/auth/")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address to continue. Open the link we sent you, or request a new one.",
        )
    return state["user_id"]


async def get_current_admin_id(request: Request, user_id: UUID = Depends(get_current_user_id)) -> UUID:
    """Allow only platform administrators (users.is_admin)."""
    if not getattr(request.state, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return user_id


# Convenient shorthand for route dependencies
CurrentUser = Depends(get_current_user_id)
CurrentAdmin = Depends(get_current_admin_id)
