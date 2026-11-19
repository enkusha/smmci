# app/models/auth_schemas.py
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, field_validator, model_validator

from app.services.password_policy import first_problem


def _require_strong(password: str, *, email: str | None = None, name: str | None = None) -> str:
    """Raise the first broken password rule (see app/services/password_policy.py)."""
    problem = first_problem(password, email=email, name=name)
    if problem:
        raise ValueError(problem)
    return password


# ── Requests ──────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        return _require_strong(v)

    @model_validator(mode="after")
    def password_not_personal(self) -> "RegisterRequest":
        _require_strong(self.password, email=str(self.email), name=self.display_name)
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        return _require_strong(v)


class VerifyEmailRequest(BaseModel):
    token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        return _require_strong(v)

    @model_validator(mode="after")
    def new_differs_from_current(self) -> "ChangePasswordRequest":
        if self.new_password == self.current_password:
            raise ValueError("New password must be different from the current password.")
        return self


# ── Responses ─────────────────────────────────────────────────────────────────

class UserPublic(BaseModel):
    id: UUID
    email: str
    display_name: str | None
    avatar_url: str | None
    is_active: bool
    is_verified: bool
    is_admin: bool = False
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    success: bool = True
    message: str
    user: UserPublic | None = None


class MeResponse(BaseModel):
    success: bool = True
    user: UserPublic