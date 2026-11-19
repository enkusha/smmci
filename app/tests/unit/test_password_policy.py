"""Password strength policy: rules, score, schema/route integration, frontend parity."""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.auth_schemas import ChangePasswordRequest, RegisterRequest, ResetPasswordRequest
from app.services.password_policy import (
    COMMON_PASSWORDS,
    first_problem,
    password_problems,
    strength_label,
    strength_score,
)

STRONG = "Tq7#vLm2pXw9"


@pytest.mark.parametrize("password", [STRONG, "Coffee-Lion7", "Blue!Horse42River", "Correct-Horse-Battery-9", "ሰላም#Abc12"])
def test_strong_passwords_pass(password):
    assert password_problems(password) == []


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("Ab1!xyz", "at least 8"),
        ("A" * 30 + "b1!" + "c" * 40, "at most 64"),
        ("tq7#vlm2pxw9", "uppercase"),
        ("TQ7#VLM2PXW9", "lowercase"),
        ("Tqx#vLmypXwz", "digit"),
        ("Tq7xvLm2pXw9", "special character"),
        ("Password1!", "too common"),
        ("P@ssw0rd2024!", "too common"),       # leetspeak + year
        ("Ethiopia@2024", "too common"),
        ("MyPassword#77", "too common"),       # common word with little around it
        ("Xaaaa#1bcyz", "4 or more times"),
        ("Zq#12345Wtr", "sequences"),
        ("Qwert#9Lmx", "sequences"),            # keyboard row
        ("Zz9!Zz9!Zz9!", "5 different"),
    ],
)
def test_weak_passwords_rejected_with_reason(password, fragment):
    problems = password_problems(password)
    assert any(fragment in p for p in problems), problems


def test_personal_information_rejected():
    assert "your name or email" in first_problem("Enkugirm#5x", email="enkugirm.19o4@gmail.com")
    assert "your name or email" in first_problem("Girma!Strong9", email="x@y.com", name="Enku Girma")
    assert first_problem("Girma!Strong9", email="x@y.com", name="Ab") is None  # short name parts ignored


def test_bcrypt_byte_limit_enforced():
    # 30 Ge'ez characters = 90 bytes, over bcrypt's 72-byte limit.
    assert any("at most" in p for p in password_problems("ሀ" * 30 + "Aa1!"))


def test_strength_score_and_labels():
    assert strength_score("") == 0
    assert strength_score("weak") == 0
    assert strength_score("Password1!") == 1           # right character mix, but common
    assert strength_score("Kx7#mPq2") == 2             # passes every rule, short
    assert strength_score("Coffee-Lion7") == 3
    assert strength_score("Blue!Horse42River") == 4
    assert [strength_label(i) for i in range(5)] == ["Very weak", "Weak", "Fair", "Good", "Strong"]


def test_register_rejects_password_with_email_name():
    with pytest.raises(ValidationError, match="your name or email"):
        RegisterRequest(accept_terms=True, email="selamawit@example.com", password="Selamawit#9x", display_name="S")


def test_register_rejects_password_with_display_name():
    with pytest.raises(ValidationError, match="your name or email"):
        RegisterRequest(accept_terms=True, email="a@b.com", password="Kebedech!77x", display_name="Kebedech Alemu")


def test_change_password_must_differ_from_current():
    with pytest.raises(ValidationError, match="different from the current"):
        ChangePasswordRequest(current_password=STRONG, new_password=STRONG)


def test_reset_rejects_personal_password_without_using_up_the_link():
    from app.routes import auth

    user = {"id": uuid4(), "email": "abebech@example.com", "display_name": "Abebech"}
    consume = AsyncMock(return_value=user["id"])
    with (
        patch.object(auth, "peek_password_reset_token", AsyncMock(return_value=user["id"])),
        patch.object(auth, "get_user_by_id", AsyncMock(return_value=user)),
        patch.object(auth, "consume_password_reset_token", consume),
    ):
        import asyncio

        with pytest.raises(HTTPException) as exc:
            asyncio.run(auth.reset_password(ResetPasswordRequest(token="t", new_password="Abebech#2026x")))
    assert exc.value.status_code == 422
    consume.assert_not_awaited()  # the reset link is still valid


def test_frontend_mirror_uses_the_same_common_password_list():
    ts = Path(__file__).resolve().parents[3] / "frontend" / "lib" / "password-policy.ts"
    block = re.search(r"COMMON_PASSWORDS = new Set\(`(.*?)`", ts.read_text(encoding="utf-8"), re.S)
    assert block, "COMMON_PASSWORDS not found in frontend/lib/password-policy.ts"
    assert set(block.group(1).split()) == set(COMMON_PASSWORDS)


def test_register_requires_accepting_terms():
    with pytest.raises(ValidationError, match="Terms of Service and Privacy Policy"):
        RegisterRequest(email="a@b.com", password=STRONG)
    with pytest.raises(ValidationError, match="Terms of Service and Privacy Policy"):
        RegisterRequest(email="a@b.com", password=STRONG, accept_terms=False)
    assert RegisterRequest(email="a@b.com", password=STRONG, accept_terms=True).accept_terms is True
