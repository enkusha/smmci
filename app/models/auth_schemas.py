# app/models/auth_schemas.py
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, computed_field, field_validator, model_validator

from app.services.password_policy import first_problem


def _require_strong(password: str, *, email: str | None = None, name: str | None = None) -> str:
    """Raise the first broken password rule (see app/services/password_policy.py)."""
    problem = first_problem(password, email=email, name=name)
    if problem:
        raise ValueError(problem)
    return password


# ── Requests ──────────────────────────────────────────────────────────────────

# Version of the Terms of Service and Privacy Policy users accept at sign-up.
# Change it whenever frontend/app/terms or frontend/app/privacy changes materially.
TERMS_VERSION = "2026-11-19"


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str | None = None
    accept_terms: bool = Field(default=False, validate_default=True)

    @field_validator("accept_terms")
    @classmethod
    def terms_must_be_accepted(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the Terms of Service and Privacy Policy to create an account.")
        return v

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
    terms_accepted_at: datetime | None = None
    terms_version: str | None = None
    youtube_prompt_skipped_at: datetime | None = None

    model_config = {"from_attributes": True}

    @computed_field  # type: ignore[prop-decorator]
    @property
    def email_verification_required(self) -> bool:
        """True while this user must still open the verification link to use the system."""
        from app.config import settings
        return settings.require_email_verification and not self.is_verified


class AuthResponse(BaseModel):
    success: bool = True
    message: str
    user: UserPublic | None = None


class MeResponse(BaseModel):
    success: bool = True
    user: UserPublic