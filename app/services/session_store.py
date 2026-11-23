"""
Server-side session store.

The session cookie (signed by Starlette's SessionMiddleware) holds only
{"sid": <random token>}. The session row lives in user_sessions, so the server
decides whether it is still valid:

  - revoked   – logout, password change/reset, admin deactivation,
                "sign out this / other devices";
  - expired   – older than SESSION_ABSOLUTE_HOURS (default 7 days);
  - idle      – no request for SESSION_IDLE_MINUTES (default 120).

Only the SHA-256 hash of the token is stored, so a database leak does not
reveal usable cookies. Login attempts are recorded for brute-force lockout.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.config import settings
from app.db.pool import execute, fetch, fetchrow

TOUCH_EVERY_SECONDS = 60  # last_seen_at is written at most once a minute


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def client_ip(request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for") if hasattr(request, "headers") else None
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    client = getattr(request, "client", None)
    return client.host[:64] if client and client.host else None


def _user_agent(request) -> str | None:
    ua = request.headers.get("user-agent") if hasattr(request, "headers") else None
    return ua[:300] if ua else None


async def create_session(user_id: UUID, request) -> str:
    """Create a session row and return the raw token for the cookie."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=settings.session_absolute_hours)
    await execute(
        """
        INSERT INTO user_sessions (user_id, session_token, expires_at, ip_address, user_agent)
        VALUES ($1, $2, $3, $4, $5)
        """,
        user_id, _hash(token), expires, client_ip(request), _user_agent(request),
    )
    return token


async def validate_session(token: str) -> dict | None:
    """Return {session_id, user_id, is_active, is_admin, is_verified} or None if not valid."""
    row = await fetchrow(
        """
        SELECT s.id AS session_id, s.user_id, s.last_seen_at, u.is_active, u.is_admin, u.is_verified
        FROM user_sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.session_token = $1
          AND s.revoked_at IS NULL
          AND s.expires_at > NOW()
          AND s.last_seen_at > NOW() - make_interval(mins => $2)
        """,
        _hash(token), settings.session_idle_minutes,
    )
    if not row:
        return None
    if (datetime.now(timezone.utc) - row["last_seen_at"]).total_seconds() > TOUCH_EVERY_SECONDS:
        await execute("UPDATE user_sessions SET last_seen_at = NOW() WHERE id = $1", row["session_id"])
    return dict(row)


async def revoke_token(token: str, reason: str) -> None:
    await execute(
        "UPDATE user_sessions SET revoked_at = NOW(), revoked_reason = $2 WHERE session_token = $1 AND revoked_at IS NULL",
        _hash(token), reason,
    )


async def revoke_session(user_id: UUID, session_id: UUID, reason: str) -> bool:
    """Revoke one of the user's own sessions. False if not found / not theirs."""
    found = await fetchrow(
        """
        UPDATE user_sessions SET revoked_at = NOW(), revoked_reason = $3
        WHERE id = $2 AND user_id = $1 AND revoked_at IS NULL
        RETURNING id
        """,
        user_id, session_id, reason,
    )
    return found is not None


async def revoke_all_sessions(user_id: UUID, reason: str, except_session_id: UUID | None = None) -> int:
    rows = await fetch(
        """
        UPDATE user_sessions SET revoked_at = NOW(), revoked_reason = $2
        WHERE user_id = $1 AND revoked_at IS NULL AND ($3::uuid IS NULL OR id <> $3)
        RETURNING id
        """,
        user_id, reason, except_session_id,
    )
    return len(rows)


async def list_active_sessions(user_id: UUID) -> list[dict]:
    rows = await fetch(
        """
        SELECT id, created_at, last_seen_at, expires_at, ip_address, user_agent
        FROM user_sessions
        WHERE user_id = $1 AND revoked_at IS NULL AND expires_at > NOW()
          AND last_seen_at > NOW() - make_interval(mins => $2)
        ORDER BY last_seen_at DESC
        """,
        user_id, settings.session_idle_minutes,
    )
    return [dict(r) for r in rows]


async def cleanup_sessions() -> None:
    """Delete long-dead sessions and old login attempts (run at startup)."""
    await execute(
        "DELETE FROM user_sessions WHERE COALESCE(revoked_at, expires_at) < NOW() - INTERVAL '30 days'"
    )
    await execute("DELETE FROM login_attempts WHERE attempted_at < NOW() - INTERVAL '30 days'")


# ── brute-force protection ───────────────────────────────────────────────────

async def record_login_attempt(email: str, request, success: bool) -> None:
    await execute(
        "INSERT INTO login_attempts (email, ip_address, success) VALUES ($1, $2, $3)",
        email.strip().lower(), client_ip(request), success,
    )


async def lockout_minutes_left(email: str) -> int:
    """
    Minutes until this email may try again, or 0. Locked after
    LOGIN_MAX_FAILURES failed attempts within LOGIN_LOCKOUT_MINUTES since the
    last successful login.
    """
    window = settings.login_lockout_minutes
    row = await fetchrow(
        """
        SELECT COUNT(*) AS failures, MIN(attempted_at) AS first_failure
        FROM (
            SELECT attempted_at FROM login_attempts
            WHERE email = $1 AND NOT success
              AND attempted_at > NOW() - make_interval(mins => $2)
              AND attempted_at > COALESCE(
                  (SELECT MAX(attempted_at) FROM login_attempts WHERE email = $1 AND success),
                  '-infinity'::timestamptz)
            ORDER BY attempted_at DESC
            LIMIT $3
        ) recent
        """,
        email.strip().lower(), window, settings.login_max_failures,
    )
    if not row or row["failures"] < settings.login_max_failures:
        return 0
    unlock = row["first_failure"] + timedelta(minutes=window)
    left = (unlock - datetime.now(timezone.utc)).total_seconds() / 60
    return max(1, int(left + 0.999))
