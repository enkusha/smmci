"""Unverified accounts may only use their own /auth/ endpoints until they verify."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.middleware import auth
from app.models.auth_schemas import UserPublic


def _request(path: str):
    return SimpleNamespace(session={"sid": "token"}, state=SimpleNamespace(), url=SimpleNamespace(path=path))


def _state(verified: bool):
    return {"session_id": uuid4(), "user_id": uuid4(), "is_active": True, "is_admin": False, "is_verified": verified}


def _call(path: str, verified: bool, required: bool = True):
    with (
        patch.object(auth, "validate_session", AsyncMock(return_value=_state(verified))),
        patch.object(auth.settings, "require_email_verification", required),
    ):
        return asyncio.run(auth.get_current_user_id(_request(path)))


@pytest.mark.parametrize("path", ["/workspaces", "/workspaces/abc/sources", "/social-accounts/youtube/connect-url", "/admin/overview"])
def test_unverified_user_is_blocked_outside_auth(path):
    with pytest.raises(HTTPException) as exc:
        _call(path, verified=False)
    assert exc.value.status_code == 403
    assert "verify your email" in exc.value.detail


@pytest.mark.parametrize("path", ["/auth/me", "/auth/logout", "/auth/resend-verification", "/auth/sessions", "/auth/change-password"])
def test_unverified_user_keeps_account_endpoints(path):
    assert _call(path, verified=False) is not None


def test_verified_user_is_not_blocked():
    assert _call("/workspaces", verified=True) is not None


def test_gate_can_be_switched_off():
    assert _call("/workspaces", verified=False, required=False) is not None


def _user(verified: bool) -> UserPublic:
    return UserPublic(id=uuid4(), email="a@b.com", display_name=None, avatar_url=None, is_active=True,
                      is_verified=verified, created_at="2026-11-23T00:00:00Z")


def test_user_payload_tells_the_website_to_show_the_verify_screen():
    with patch.object(auth.settings, "require_email_verification", True):
        assert _user(False).model_dump()["email_verification_required"] is True
        assert _user(True).model_dump()["email_verification_required"] is False
    with patch.object(auth.settings, "require_email_verification", False):
        assert _user(False).model_dump()["email_verification_required"] is False
