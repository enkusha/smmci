# app/routes/auth.py
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.middleware.auth import CurrentUser
from app.models.auth_schemas import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TERMS_VERSION,
    UserPublic,
    VerifyEmailRequest,
)
from app.services.auth_repository import (
    consume_email_verification_token,
    consume_password_reset_token,
    create_email_verification_token,
    create_password_reset_token,
    create_user,
    get_any_user_by_email,
    get_password_hash,
    get_user_by_email,
    get_user_by_id,
    mark_user_verified,
    mark_youtube_prompt_skipped,
    peek_password_reset_token,
    promote_configured_admins,
    update_password_hash,
)
from app.services.email import send_password_reset_email, send_verification_email
from app.services.session_store import (
    create_session,
    list_active_sessions,
    lockout_minutes_left,
    record_login_attempt,
    revoke_all_sessions,
    revoke_session,
    revoke_token,
)
from app.services.password import hash_password, verify_password
from app.services.password_policy import first_problem
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])


async def _start_session(request: Request, user_id: UUID) -> None:
    """Sign in: drop any previous session (prevents session fixation) and
    issue a fresh random token whose session row lives on the server."""
    old = request.session.get("sid")
    if old:
        await revoke_token(old, "replaced_by_login")
    request.session.clear()
    request.session["sid"] = await create_session(user_id, request)


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/register
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user with email + password",
)
async def register(body: RegisterRequest, request: Request) -> AuthResponse:
    # Reject if email already exists — use a generic message to avoid enumeration
    existing = await get_any_user_by_email(body.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    pw_hash = hash_password(body.password)
    user = await create_user(
        email=body.email,
        password_hash=pw_hash,
        display_name=body.display_name,
        terms_version=TERMS_VERSION,  # accept_terms is required by RegisterRequest
    )

    # Accounts listed in ADMIN_EMAILS become platform admins.
    if await promote_configured_admins(user.id):
        user = user.model_copy(update={"is_admin": True})

    # Issue email verification token and send welcome email
    token = await create_email_verification_token(user.id)
    await send_verification_email(to=str(user.email), token=token)

    # Log user in immediately
    await _start_session(request, user.id)

    logger.info("[Auth] New user registered: %s", user.id)
    return AuthResponse(
        message="Account created. Please check your email to verify your address.",
        user=user,
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/login
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Log in with email + password",
)
async def login(body: LoginRequest, request: Request) -> AuthResponse:
    minutes = await lockout_minutes_left(body.email)
    if minutes:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}, or reset your password.",
        )

    user_row = await get_user_by_email(body.email)

    if user_row:
        stored_hash = await get_password_hash(user_row["id"])
        password_ok = stored_hash is not None and verify_password(body.password, stored_hash)
    else:
        # Timing-safe: do a dummy verify to maintain equal response time
        # even when the user does not exist.
        dummy_hash = "$2b$12$C6UzMDM.H6dfI/f/IKxGhuLepu6Y4Q8K8V3lFhN4w5N0P7sF6H7Ga"
        verify_password(body.password, dummy_hash)
        password_ok = False

    if not user_row or not password_ok:
        await record_login_attempt(body.email, request, success=False)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if await promote_configured_admins(user_row["id"]):
        user_row["is_admin"] = True

    await record_login_attempt(body.email, request, success=True)
    await _start_session(request, user_row["id"])
    user = UserPublic.model_validate(user_row)

    logger.info("[Auth] User logged in: %s", user.id)
    return AuthResponse(message="Logged in successfully.", user=user)
# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/logout
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/logout",
    response_model=AuthResponse,
    summary="Log out and clear session",
)
async def logout(request: Request) -> AuthResponse:
    token = request.session.get("sid")
    if token:
        await revoke_token(token, "logout")  # the cookie stops working on the server too
    request.session.clear()
    return AuthResponse(message="Logged out successfully.")


# ─────────────────────────────────────────────────────────────────────────────
# Active sessions (devices)
# ─────────────────────────────────────────────────────────────────────────────
@router.get("/sessions", summary="List my active sessions (devices)")
async def my_sessions(request: Request, user_id: UUID = CurrentUser) -> dict:
    current = getattr(request.state, "session_id", None)
    sessions = await list_active_sessions(user_id)
    return {
        "sessions": [
            {
                "id": str(s["id"]),
                "created_at": s["created_at"],
                "last_seen_at": s["last_seen_at"],
                "expires_at": s["expires_at"],
                "ip_address": s["ip_address"],
                "user_agent": s["user_agent"],
                "current": s["id"] == current,
            }
            for s in sessions
        ],
        "idle_timeout_minutes": settings.session_idle_minutes,
    }


@router.post("/sessions/revoke-others", summary="Sign out all other devices")
async def revoke_other_sessions(request: Request, user_id: UUID = CurrentUser) -> dict:
    n = await revoke_all_sessions(user_id, "signed_out_by_user", except_session_id=request.state.session_id)
    return {"message": f"Signed out {n} other session{'s' if n != 1 else ''}.", "revoked": n}


@router.delete("/sessions/{session_id}", summary="Sign out one session")
async def revoke_one_session(session_id: UUID, request: Request, user_id: UUID = CurrentUser) -> dict:
    if not await revoke_session(user_id, session_id, "signed_out_by_user"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    if session_id == request.state.session_id:
        request.session.clear()
    return {"message": "Session signed out."}


# ─────────────────────────────────────────────────────────────────────────────
# GET /auth/me
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/me",
    response_model=MeResponse,
    summary="Get the current authenticated user",
)
async def me(user_id: UUID = CurrentUser) -> MeResponse:
    user_row = await get_user_by_id(user_id)
    if not user_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return MeResponse(user=UserPublic.model_validate(user_row))


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/verify-email
# Called when the user clicks the link in their verification email
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/verify-email",
    response_model=AuthResponse,
    summary="Verify email address using token from email",
)
async def verify_email(body: VerifyEmailRequest) -> AuthResponse:
    user_id = await consume_email_verification_token(body.token)

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification link. Please request a new one.",
        )

    await mark_user_verified(user_id)
    logger.info("[Auth] Email verified for user: %s", user_id)
    return AuthResponse(message="Email verified successfully. Your account is now active.")


# ─────────────────────────────────────────────────────────────────────────────
# GET /auth/verify-email  (link from email clicks here)
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/verify-email",
    summary="Email verification link handler — redirects to frontend",
    include_in_schema=False,
)
async def verify_email_link(token: str) -> RedirectResponse:
    """
    The email link points here. We verify the token and redirect to the
    frontend with a success or error param.
    """
    user_id = await consume_email_verification_token(token)
    frontend = settings.frontend_url

    if not user_id:
        return RedirectResponse(
            url=f"{frontend}/verify-email?error=invalid_token",
            status_code=status.HTTP_302_FOUND,
        )

    await mark_user_verified(user_id)
    logger.info("[Auth] Email verified via link for user: %s", user_id)
    return RedirectResponse(
        url=f"{frontend}/verify-email?success=true",
        status_code=status.HTTP_302_FOUND,
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/resend-verification
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/resend-verification",
    response_model=AuthResponse,
    summary="Resend email verification link",
)
async def resend_verification(user_id: UUID = CurrentUser) -> AuthResponse:
    user_row = await get_user_by_id(user_id)

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found.")

    if user_row["is_verified"]:
        return AuthResponse(message="Your email is already verified.")

    token = await create_email_verification_token(user_id)
    await send_verification_email(to=user_row["email"], token=token)

    return AuthResponse(message="Verification email resent. Please check your inbox.")


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/forgot-password
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/forgot-password",
    response_model=AuthResponse,
    summary="Request a password reset email",
)
async def forgot_password(body: ForgotPasswordRequest) -> AuthResponse:
    user_row = await get_user_by_email(body.email)

    # Always return the same response — prevents email enumeration
    generic = AuthResponse(
        message="If an account with that email exists, you'll receive a reset link shortly."
    )

    if not user_row:
        return generic

    token = await create_password_reset_token(user_row["id"])
    await send_password_reset_email(to=user_row["email"], token=token)

    logger.info("[Auth] Password reset requested for user: %s", user_row["id"])
    return generic


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/onboarding/skip-youtube  (authenticated)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/onboarding/skip-youtube",
    response_model=MeResponse,
    summary="Skip connecting a YouTube account (it can be connected later in Settings)",
)
async def skip_youtube_connect(user_id: UUID = CurrentUser) -> MeResponse:
    row = await mark_youtube_prompt_skipped(user_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return MeResponse(user=UserPublic.model_validate(row))


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/reset-password
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/reset-password",
    response_model=AuthResponse,
    summary="Reset password using token from email",
)
async def reset_password(body: ResetPasswordRequest) -> AuthResponse:
    # Check the password against the user's name/email before using up the link,
    # so a rejected password does not cost the user their reset link.
    pending_user_id = await peek_password_reset_token(body.token)
    if pending_user_id:
        _reject_personal_password(body.new_password, await get_user_by_id(pending_user_id))

    user_id = await consume_password_reset_token(body.token)

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset link. Please request a new one.",
        )

    new_hash = hash_password(body.new_password)
    await update_password_hash(user_id, new_hash)
    # Opening the reset link proves the user controls the email address.
    await mark_user_verified(user_id)
    # Whoever had the old password may still be signed in: end every session.
    await revoke_all_sessions(user_id, "password_reset")

    logger.info("[Auth] Password reset completed for user: %s", user_id)
    return AuthResponse(message="Password reset successfully. You can now log in.")


# ─────────────────────────────────────────────────────────────────────────────
# POST /auth/change-password  (authenticated)
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/change-password",
    response_model=AuthResponse,
    summary="Change password (requires current password)",
)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user_id: UUID = CurrentUser,
) -> AuthResponse:
    stored_hash = await get_password_hash(user_id)

    if not stored_hash or not verify_password(body.current_password, stored_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    if verify_password(body.new_password, stored_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password.",
        )

    _reject_personal_password(body.new_password, await get_user_by_id(user_id))

    new_hash = hash_password(body.new_password)
    await update_password_hash(user_id, new_hash)
    # Keep this session signed in; sessions on other devices are ended.
    await revoke_all_sessions(user_id, "password_changed", except_session_id=request.state.session_id)

    logger.info("[Auth] Password changed for user: %s", user_id)
    return AuthResponse(message="Password changed successfully.")


def _reject_personal_password(password: str, user: dict | None) -> None:
    """422 if the new password contains the user's name or email (see password_policy)."""
    if not user:
        return
    problem = first_problem(password, email=user.get("email"), name=user.get("display_name"))
    if problem:
        raise HTTPException(status_code=422, detail=problem)
