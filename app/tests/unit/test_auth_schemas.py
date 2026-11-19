
import pytest
from uuid import uuid4
from datetime import datetime, timezone
from pydantic import ValidationError

from app.models.auth_schemas import (
    RegisterRequest,
    LoginRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
    ChangePasswordRequest,
    UserPublic,
    AuthResponse,
    MeResponse,
)


# ── Helper ────────────────────────────────────────────────────────────────────

def make_user_public(**overrides) -> dict:
    base = {
        "id": uuid4(),
        "email": "user@example.com",
        "display_name": "Test User",
        "avatar_url": None,
        "is_active": True,
        "is_verified": True,
        "created_at": datetime.now(timezone.utc),
    }
    return {**base, **overrides}


# ── RegisterRequest ───────────────────────────────────────────────────────────

class TestRegisterRequest:

    def test_valid_payload_is_accepted(self):
        req = RegisterRequest(accept_terms=True, email="alice@example.com", password="Tq7#vLm2pXw9")
        assert req.email == "alice@example.com"
        assert req.display_name is None

    def test_display_name_is_optional(self):
        req = RegisterRequest(accept_terms=True, email="alice@example.com", password="Tq7#vLm2pXw9", display_name="Alice")
        assert req.display_name == "Alice"


    def test_invalid_email_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(accept_terms=True, email="not-an-email", password="Tq7#vLm2pXw9")
        assert "email" in str(exc_info.value).lower()

    def test_missing_email_raises(self):
        with pytest.raises(ValidationError):
            RegisterRequest(accept_terms=True, password="Tq7#vLm2pXw9")

    def test_missing_password_raises(self):
        with pytest.raises(ValidationError):
            RegisterRequest(accept_terms=True, email="alice@example.com")

    # ── Password strength ─────────────────────────────────────────────────────

    def test_password_too_short_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(accept_terms=True, email="a@b.com", password="Sh0rt")
        assert "8 characters" in str(exc_info.value)

    def test_password_no_uppercase_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(accept_terms=True, email="a@b.com", password="alllower1")
        assert "uppercase" in str(exc_info.value)

    def test_password_no_digit_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            RegisterRequest(accept_terms=True, email="a@b.com", password="NoDigitsHere")
        assert "digit" in str(exc_info.value)

    def test_password_boundary_exactly_8_chars(self):
        """8 characters meeting every rule should pass."""
        req = RegisterRequest(accept_terms=True, email="a@b.com", password="Kx7#mPq2")
        assert req.password == "Kx7#mPq2"

    def test_password_boundary_7_chars_fails(self):
        with pytest.raises(ValidationError):
            RegisterRequest(accept_terms=True, email="a@b.com", password="Secr1!!")


# ── LoginRequest ──────────────────────────────────────────────────────────────

class TestLoginRequest:

    def test_valid_login(self):
        req = LoginRequest(email="alice@example.com", password="anypassword")
        assert req.email == "alice@example.com"

    def test_login_does_not_validate_password_strength(self):
        """Login should accept any password string — validation happens server-side."""
        req = LoginRequest(email="a@b.com", password="weak")
        assert req.password == "weak"

    def test_missing_email_raises(self):
        with pytest.raises(ValidationError):
            LoginRequest(password="Tq7#vLm2pXw9")

    def test_missing_password_raises(self):
        with pytest.raises(ValidationError):
            LoginRequest(email="a@b.com")


# ── ForgotPasswordRequest ─────────────────────────────────────────────────────

class TestForgotPasswordRequest:

    def test_valid_email(self):
        req = ForgotPasswordRequest(email="alice@example.com")
        assert req.email == "alice@example.com"

    def test_invalid_email_raises(self):
        with pytest.raises(ValidationError):
            ForgotPasswordRequest(email="not-valid")

    def test_missing_email_raises(self):
        with pytest.raises(ValidationError):
            ForgotPasswordRequest()


# ── ResetPasswordRequest ──────────────────────────────────────────────────────

class TestResetPasswordRequest:

    def test_valid_reset(self):
        req = ResetPasswordRequest(token="abc123token", new_password="Rk4!zHn8sYc3")
        assert req.token == "abc123token"

    def test_weak_new_password_raises(self):
        with pytest.raises(ValidationError):
            ResetPasswordRequest(token="tok", new_password="weak")

    def test_missing_token_raises(self):
        with pytest.raises(ValidationError):
            ResetPasswordRequest(new_password="Rk4!zHn8sYc3")

    def test_password_no_uppercase_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            ResetPasswordRequest(token="tok", new_password="newpass1")
        assert "uppercase" in str(exc_info.value)

    def test_password_no_digit_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            ResetPasswordRequest(token="tok", new_password="NewPassNoDigit")
        assert "digit" in str(exc_info.value)


# ── VerifyEmailRequest ────────────────────────────────────────────────────────

class TestVerifyEmailRequest:

    def test_valid_token(self):
        req = VerifyEmailRequest(token="verify-token-xyz")
        assert req.token == "verify-token-xyz"

    def test_missing_token_raises(self):
        with pytest.raises(ValidationError):
            VerifyEmailRequest()


# ── ChangePasswordRequest ─────────────────────────────────────────────────────

class TestChangePasswordRequest:

    def test_valid_change(self):
        req = ChangePasswordRequest(current_password="OldPass1", new_password="Rk4!zHn8sYc3")
        assert req.new_password == "Rk4!zHn8sYc3"

    def test_new_password_weak_raises(self):
        with pytest.raises(ValidationError):
            ChangePasswordRequest(current_password="OldPass1", new_password="weak")

    def test_current_password_has_no_strength_validation(self):
        """Current password is verified against DB, not re-validated."""
        req = ChangePasswordRequest(current_password="weak", new_password="Rk4!zHn8sYc3")
        assert req.current_password == "weak"

    def test_missing_current_password_raises(self):
        with pytest.raises(ValidationError):
            ChangePasswordRequest(new_password="Rk4!zHn8sYc3")

    def test_missing_new_password_raises(self):
        with pytest.raises(ValidationError):
            ChangePasswordRequest(current_password="OldPass1")


# ── UserPublic ────────────────────────────────────────────────────────────────

class TestUserPublic:

    def test_valid_user_public(self):
        user = UserPublic(**make_user_public())
        assert user.is_active is True
        assert user.is_verified is True

    def test_optional_fields_can_be_none(self):
        user = UserPublic(**make_user_public(display_name=None, avatar_url=None))
        assert user.display_name is None
        assert user.avatar_url is None

    def test_from_attributes_orm_mode(self):
        """Verify orm-mode config is set (from_attributes=True)."""
        assert UserPublic.model_config.get("from_attributes") is True

    def test_missing_required_id_raises(self):
        payload = make_user_public()
        del payload["id"]
        with pytest.raises(ValidationError):
            UserPublic(**payload)


# ── AuthResponse ──────────────────────────────────────────────────────────────

class TestAuthResponse:

    def test_success_response_defaults(self):
        resp = AuthResponse(message="Logged in")
        assert resp.success is True
        assert resp.user is None

    def test_response_with_user(self):
        user = UserPublic(**make_user_public())
        resp = AuthResponse(message="Welcome", user=user)
        assert resp.user.email == "user@example.com"

    def test_failure_response(self):
        resp = AuthResponse(success=False, message="Invalid credentials")
        assert resp.success is False


# ── MeResponse ────────────────────────────────────────────────────────────────

class TestMeResponse:

    def test_valid_me_response(self):
        user = UserPublic(**make_user_public())
        me = MeResponse(user=user)
        assert me.success is True
        assert me.user.is_active is True

    def test_missing_user_raises(self):
        with pytest.raises(ValidationError):
            MeResponse()
