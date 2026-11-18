"""
Unit tests for app/models/schemas.py
"""
import pytest
from uuid import uuid4
from datetime import datetime, timezone
from pydantic import ValidationError

from app.models.schemas import (
    SocialAccountPublic,
    SocialAccountInternal,
    ListAccountsResponse,
    DisconnectResponse,
    HealthResponse,
    GoogleTokenResponse,
    GoogleUserInfo,
    YouTubeThumbnail,
    YouTubeThumbnails,
    YouTubeSnippet,
    YouTubeStatistics,
    YouTubeChannel,
    TokenRefreshResult,
    ConnectAccountResult,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def now():
    return datetime.now(timezone.utc)


def make_social_account(**overrides) -> dict:
    base = {
        "id": uuid4(),
        "user_id": uuid4(),
        "platform": "youtube",
        "platform_user_id": "UCxxxxxx",
        "platform_username": "testchannel",
        "platform_email": "channel@example.com",
        "avatar_url": "https://example.com/avatar.jpg",
        "token_type": "Bearer",
        "scope": "https://www.googleapis.com/auth/youtube.readonly",
        "expires_at": now(),
        "is_active": True,
        "connected_at": now(),
        "last_refreshed_at": None,
        "disconnected_at": None,
        "created_at": now(),
        "updated_at": now(),
    }
    return {**base, **overrides}


def make_youtube_channel(**overrides) -> dict:
    base = {
        "id": "UCxxxxxxxx",
        "snippet": YouTubeSnippet(title="Test Channel"),
        "statistics": YouTubeStatistics(),
    }
    return {**base, **overrides}


# ── SocialAccountPublic ───────────────────────────────────────────────────────

class TestSocialAccountPublic:

    def test_valid_account(self):
        account = SocialAccountPublic(**make_social_account())
        assert account.platform == "youtube"
        assert account.is_active is True

    def test_optional_fields_can_be_none(self):
        account = SocialAccountPublic(**make_social_account(
            platform_username=None,
            platform_email=None,
            avatar_url=None,
            scope=None,
            expires_at=None,
            last_refreshed_at=None,
            disconnected_at=None,
        ))
        assert account.platform_username is None
        assert account.avatar_url is None

    def test_orm_mode_enabled(self):
        assert SocialAccountPublic.model_config.get("from_attributes") is True

    def test_no_token_fields_exposed(self):
        """Public model must NOT have access_token or refresh_token."""
        account = SocialAccountPublic(**make_social_account())
        assert not hasattr(account, "access_token")
        assert not hasattr(account, "refresh_token")

    def test_missing_required_id_raises(self):
        payload = make_social_account()
        del payload["id"]
        with pytest.raises(ValidationError):
            SocialAccountPublic(**payload)


# ── SocialAccountInternal ─────────────────────────────────────────────────────

class TestSocialAccountInternal:

    def test_includes_token_fields(self):
        account = SocialAccountInternal(
            **make_social_account(),
            access_token="ya29.access_token_here",
            refresh_token="1//refresh_token_here",
        )
        assert account.access_token == "ya29.access_token_here"
        assert account.refresh_token == "1//refresh_token_here"

    def test_refresh_token_optional(self):
        account = SocialAccountInternal(
            **make_social_account(),
            access_token="ya29.access_token_here",
            refresh_token=None,
        )
        assert account.refresh_token is None

    def test_missing_access_token_raises(self):
        with pytest.raises(ValidationError):
            SocialAccountInternal(**make_social_account())

    def test_inherits_public_fields(self):
        account = SocialAccountInternal(
            **make_social_account(),
            access_token="ya29.token",
            refresh_token=None,
        )
        assert account.platform == "youtube"
        assert account.is_active is True


# ── ListAccountsResponse ──────────────────────────────────────────────────────

class TestListAccountsResponse:

    def test_default_success_true(self):
        resp = ListAccountsResponse(
            data=[SocialAccountPublic(**make_social_account())],
            count=1,
        )
        assert resp.success is True
        assert resp.count == 1

    def test_empty_list(self):
        resp = ListAccountsResponse(data=[], count=0)
        assert resp.data == []
        assert resp.count == 0

    def test_missing_data_raises(self):
        with pytest.raises(ValidationError):
            ListAccountsResponse(count=0)


# ── DisconnectResponse ────────────────────────────────────────────────────────

class TestDisconnectResponse:

    def test_valid_disconnect(self):
        resp = DisconnectResponse(message="Account disconnected.")
        assert resp.success is True
        assert resp.message == "Account disconnected."

    def test_success_default_true(self):
        resp = DisconnectResponse(message="done")
        assert resp.success is True

    def test_missing_message_raises(self):
        with pytest.raises(ValidationError):
            DisconnectResponse()


# ── HealthResponse ────────────────────────────────────────────────────────────

class TestHealthResponse:

    def test_valid_health(self):
        health = HealthResponse(status="ok", db="connected", timestamp=now())
        assert health.status == "ok"
        assert health.db == "connected"

    def test_missing_status_raises(self):
        with pytest.raises(ValidationError):
            HealthResponse(db="connected", timestamp=now())


# ── GoogleTokenResponse ───────────────────────────────────────────────────────

class TestGoogleTokenResponse:

    def test_valid_token_response(self):
        resp = GoogleTokenResponse(
            access_token="ya29.access",
            expires_in=3599,
            token_type="Bearer",
            scope="https://www.googleapis.com/auth/youtube.readonly",
        )
        assert resp.access_token == "ya29.access"
        assert resp.refresh_token is None
        assert resp.id_token is None

    def test_full_token_response(self):
        resp = GoogleTokenResponse(
            access_token="ya29.access",
            refresh_token="1//refresh",
            expires_in=3599,
            token_type="Bearer",
            scope="profile email",
            id_token="eyJhbGciOiJSUzI1NiJ9...",
        )
        assert resp.refresh_token == "1//refresh"
        assert resp.id_token is not None

    def test_missing_required_fields_raises(self):
        with pytest.raises(ValidationError):
            GoogleTokenResponse(access_token="ya29.access")


# ── GoogleUserInfo ────────────────────────────────────────────────────────────

class TestGoogleUserInfo:

    def test_valid_user_info(self):
        info = GoogleUserInfo(
            sub="108204959234234",
            email="user@example.com",
            email_verified=True,
            name="Test User",
            picture="https://lh3.googleusercontent.com/photo.jpg",
        )
        assert info.sub == "108204959234234"
        assert info.email_verified is True

    def test_invalid_email_raises(self):
        with pytest.raises(ValidationError):
            GoogleUserInfo(
                sub="123",
                email="not-an-email",
                email_verified=True,
                name="Test",
                picture="https://example.com/pic.jpg",
            )

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            GoogleUserInfo(email="user@example.com", email_verified=True, name="Test")


# ── YouTubeThumbnail & YouTubeThumbnails ──────────────────────────────────────

class TestYouTubeThumbnails:

    def test_single_thumbnail(self):
        thumb = YouTubeThumbnail(url="https://img.youtube.com/thumb.jpg")
        assert thumb.url is not None

    def test_thumbnails_all_optional(self):
        thumbs = YouTubeThumbnails()
        assert thumbs.default is None
        assert thumbs.high is None

    def test_thumbnails_partial(self):
        thumbs = YouTubeThumbnails(
            default=YouTubeThumbnail(url="https://img.youtube.com/default.jpg"),
        )
        assert thumbs.medium is None


# ── YouTubeSnippet ────────────────────────────────────────────────────────────

class TestYouTubeSnippet:

    def test_title_required(self):
        with pytest.raises(ValidationError):
            YouTubeSnippet()

    def test_optional_fields(self):
        snippet = YouTubeSnippet(title="My Channel")
        assert snippet.description is None
        assert snippet.customUrl is None
        assert snippet.thumbnails is None

    def test_full_snippet(self):
        snippet = YouTubeSnippet(
            title="My Channel",
            description="About my channel",
            customUrl="@mychannel",
            thumbnails=YouTubeThumbnails(
                default=YouTubeThumbnail(url="https://img.youtube.com/default.jpg")
            ),
        )
        assert snippet.customUrl == "@mychannel"


# ── YouTubeStatistics ─────────────────────────────────────────────────────────

class TestYouTubeStatistics:

    def test_all_optional(self):
        stats = YouTubeStatistics()
        assert stats.subscriberCount is None
        assert stats.videoCount is None
        assert stats.viewCount is None

    def test_counts_are_strings(self):
        """YouTube API returns subscriber/view counts as strings."""
        stats = YouTubeStatistics(
            subscriberCount="1000000",
            videoCount="500",
            viewCount="50000000",
        )
        assert isinstance(stats.subscriberCount, str)


# ── YouTubeChannel ────────────────────────────────────────────────────────────

class TestYouTubeChannel:

    def test_valid_channel(self):
        channel = YouTubeChannel(
            id="UCxxxxxxxx",
            snippet=YouTubeSnippet(title="Test Channel"),
        )
        assert channel.id == "UCxxxxxxxx"
        assert channel.statistics is None

    def test_full_channel(self):
        channel = YouTubeChannel(
            id="UCxxxxxxxx",
            snippet=YouTubeSnippet(title="Test Channel", customUrl="@testchannel"),
            statistics=YouTubeStatistics(subscriberCount="500000"),
        )
        assert channel.statistics.subscriberCount == "500000"

    def test_missing_id_raises(self):
        with pytest.raises(ValidationError):
            YouTubeChannel(snippet=YouTubeSnippet(title="Test Channel"))

    def test_missing_snippet_raises(self):
        with pytest.raises(ValidationError):
            YouTubeChannel(id="UCxxxxxxxx")


# ── TokenRefreshResult ────────────────────────────────────────────────────────

class TestTokenRefreshResult:

    def test_valid_refresh_result(self):
        result = TokenRefreshResult(
            access_token="ya29.new_token",
            expires_at=now(),
        )
        assert result.access_token == "ya29.new_token"

    def test_missing_access_token_raises(self):
        with pytest.raises(ValidationError):
            TokenRefreshResult(expires_at=now())

    def test_missing_expires_at_raises(self):
        with pytest.raises(ValidationError):
            TokenRefreshResult(access_token="ya29.token")


# ── ConnectAccountResult ──────────────────────────────────────────────────────

class TestConnectAccountResult:

    def test_new_account(self):
        account = SocialAccountPublic(**make_social_account())
        result = ConnectAccountResult(account=account, is_new=True)
        assert result.is_new is True

    def test_existing_account(self):
        account = SocialAccountPublic(**make_social_account())
        result = ConnectAccountResult(account=account, is_new=False)
        assert result.is_new is False

    def test_missing_account_raises(self):
        with pytest.raises(ValidationError):
            ConnectAccountResult(is_new=True)

    def test_missing_is_new_raises(self):
        account = SocialAccountPublic(**make_social_account())
        with pytest.raises(ValidationError):
            ConnectAccountResult(account=account)
