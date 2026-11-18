"""Server-side sessions, CSRF origin check, login lockout and admin-only access."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.middleware import auth
from app.middleware.security import OriginCheckMiddleware
from app.services import session_store


def _request(session: dict) -> SimpleNamespace:
    return SimpleNamespace(session=session, state=SimpleNamespace())


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def sessions(monkeypatch):
    """Fake session table: token -> row (None = revoked/expired/idle)."""
    table: dict[str, dict | None] = {}

    async def fake_validate(token):
        return table.get(token)

    monkeypatch.setattr(auth, "validate_session", fake_validate)
    return table


def _row(**kw):
    return {"session_id": uuid4(), "user_id": uuid4(), "is_active": True, "is_admin": False, **kw}


# ── the session dependency ───────────────────────────────────────────────────

def test_no_session_is_401(sessions):
    with pytest.raises(HTTPException) as exc:
        _run(auth.get_current_user_id(_request({})))
    assert exc.value.status_code == 401


def test_valid_session_returns_user(sessions):
    row = _row()
    sessions["tok"] = row
    req = _request({"sid": "tok"})
    assert _run(auth.get_current_user_id(req)) == row["user_id"]
    assert req.state.session_id == row["session_id"]


def test_revoked_or_expired_session_is_rejected_and_cookie_cleared(sessions):
    sessions["tok"] = None  # logout / password change / idle timeout
    session = {"sid": "tok"}
    with pytest.raises(HTTPException) as exc:
        _run(auth.get_current_user_id(_request(session)))
    assert exc.value.status_code == 401
    assert session == {}


def test_unknown_token_is_rejected(sessions):
    session = {"sid": "copied-or-made-up"}
    with pytest.raises(HTTPException):
        _run(auth.get_current_user_id(_request(session)))
    assert session == {}


def test_old_cookie_format_is_cleared(sessions):
    # Signed cookie from before server-side sessions: user id but no token.
    session = {"userId": str(uuid4()), "pwv": "1000.0"}
    with pytest.raises(HTTPException) as exc:
        _run(auth.get_current_user_id(_request(session)))
    assert exc.value.status_code == 401
    assert session == {}


def test_deactivated_account_is_signed_out(sessions):
    sessions["tok"] = _row(is_active=False)
    session = {"sid": "tok"}
    with pytest.raises(HTTPException) as exc:
        _run(auth.get_current_user_id(_request(session)))
    assert exc.value.status_code == 401
    assert session == {}


def test_non_admin_gets_403(sessions):
    sessions["tok"] = _row()
    req = _request({"sid": "tok"})
    uid = _run(auth.get_current_user_id(req))
    with pytest.raises(HTTPException) as exc:
        _run(auth.get_current_admin_id(req, uid))
    assert exc.value.status_code == 403


def test_admin_is_allowed(sessions):
    sessions["tok"] = _row(is_admin=True)
    req = _request({"sid": "tok"})
    uid = _run(auth.get_current_user_id(req))
    assert _run(auth.get_current_admin_id(req, uid)) == uid


def test_admin_email_list_parsing(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "admin_emails", " A@x.com, ,b@Y.org ")
    assert settings.admin_email_list == ["a@x.com", "b@y.org"]


# ── session store ────────────────────────────────────────────────────────────

def test_only_the_token_hash_is_stored(monkeypatch):
    calls = []

    async def fake_execute(query, *args):
        calls.append(args)

    monkeypatch.setattr(session_store, "execute", fake_execute)
    req = SimpleNamespace(headers={"user-agent": "UA"}, client=SimpleNamespace(host="1.2.3.4"))
    token = _run(session_store.create_session(uuid4(), req))
    stored = calls[0][1]
    assert len(token) >= 40                      # 32 random bytes, URL-safe
    assert token not in str(calls[0])            # raw token never reaches the DB
    assert stored == session_store._hash(token) and len(stored) == 64


def test_tokens_are_unique(monkeypatch):
    async def fake_execute(query, *args):
        return None
    monkeypatch.setattr(session_store, "execute", fake_execute)
    req = SimpleNamespace(headers={}, client=None)
    assert len({_run(session_store.create_session(uuid4(), req)) for _ in range(20)}) == 20


@pytest.mark.parametrize("failures,expect_locked", [(4, False), (5, True)])
def test_login_lockout(monkeypatch, failures, expect_locked):
    first = datetime.now(timezone.utc) - timedelta(minutes=3)

    async def fake_fetchrow(query, *args):
        return {"failures": failures, "first_failure": first}

    monkeypatch.setattr(session_store, "fetchrow", fake_fetchrow)
    left = _run(session_store.lockout_minutes_left("a@b.com"))
    assert (left > 0) is expect_locked
    if expect_locked:
        assert 11 <= left <= 12                  # 15-minute window, 3 minutes passed


# ── CSRF: Origin check on state-changing requests ────────────────────────────

@pytest.fixture
def client():
    app = FastAPI()
    app.add_middleware(OriginCheckMiddleware, allowed_origins=["http://localhost:3000"])

    @app.post("/x")
    def x():
        return {"ok": True}

    @app.get("/x")
    def gx():
        return {"ok": True}

    return TestClient(app)


def test_request_from_frontend_is_allowed(client):
    assert client.post("/x", headers={"Origin": "http://localhost:3000"}).status_code == 200


def test_cross_site_post_is_blocked(client):
    r = client.post("/x", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_cross_site_referer_is_blocked(client):
    assert client.post("/x", headers={"Referer": "https://evil.example/page"}).status_code == 403


def test_get_and_non_browser_requests_are_allowed(client):
    assert client.get("/x", headers={"Origin": "https://evil.example"}).status_code == 200
    assert client.post("/x").status_code == 200   # curl / server-to-server: no cookie risk
