"""
Unit tests for app/ingestion/youtube_client.py
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.ingestion.youtube_client import (
    CommentsDisabledError,
    QUOTA_COSTS,
    QuotaExceededError,
    QuotaTracker,
    RateLimitError,
    YouTubeAPIError,
    YouTubeClient,
    YouTubeErrorCode,
    _parse_error,
)


# ── QuotaTracker ──────────────────────────────────────────────────────────────

class TestQuotaTracker:

    def test_starts_at_zero(self):
        qt = QuotaTracker()
        assert qt.used == 0
        assert qt.calls == 0

    def test_charge_search_list_costs_100(self):
        qt = QuotaTracker()
        qt.charge("search.list")
        assert qt.used == 100
        assert qt.calls == 1

    def test_charge_videos_list_costs_1(self):
        qt = QuotaTracker()
        qt.charge("videos.list")
        assert qt.used == 1
        assert qt.calls == 1

    def test_charge_comment_threads_costs_1(self):
        qt = QuotaTracker()
        qt.charge("commentThreads.list")
        assert qt.used == 1

    def test_multiple_charges_accumulate(self):
        qt = QuotaTracker()
        qt.charge("search.list")    # 100
        qt.charge("videos.list")    # 1
        qt.charge("videos.list")    # 1
        assert qt.used == 102
        assert qt.calls == 3

    def test_remaining_decreases_with_charges(self):
        qt = QuotaTracker()
        initial = qt.remaining()
        qt.charge("search.list")
        assert qt.remaining() == initial - 100

    def test_remaining_never_goes_below_zero(self):
        qt = QuotaTracker()
        qt.used = 99_999
        assert qt.remaining() == 0

    def test_unknown_endpoint_defaults_to_cost_1(self):
        qt = QuotaTracker()
        qt.charge("unknown.endpoint")
        assert qt.used == 1

    def test_elapsed_seconds_is_float(self):
        qt = QuotaTracker()
        assert isinstance(qt.elapsed_seconds(), float)


# ── QUOTA_COSTS ───────────────────────────────────────────────────────────────

class TestQuotaCosts:

    def test_search_list_is_most_expensive(self):
        assert QUOTA_COSTS["search.list"] == 100

    def test_videos_list_is_cheap(self):
        assert QUOTA_COSTS["videos.list"] == 1

    def test_comment_threads_list_is_cheap(self):
        assert QUOTA_COSTS["commentThreads.list"] == 1


# ── _parse_error ──────────────────────────────────────────────────────────────

class TestParseError:

    def _make_error_body(self, reason: str, code: int = 400, message: str = "Error") -> dict:
        return {
            "error": {
                "code": code,
                "message": message,
                "errors": [{"reason": reason, "domain": "youtube.quota"}],
            }
        }

    def test_quota_exceeded(self):
        exc = _parse_error(self._make_error_body("quotaExceeded"))
        assert isinstance(exc, QuotaExceededError)
        assert exc.code == YouTubeErrorCode.QUOTA_EXCEEDED

    def test_daily_limit_exceeded(self):
        exc = _parse_error(self._make_error_body("dailyLimitExceeded"))
        assert isinstance(exc, QuotaExceededError)

    def test_rate_limited(self):
        exc = _parse_error(self._make_error_body("rateLimitExceeded"))
        assert isinstance(exc, RateLimitError)
        assert exc.code == YouTubeErrorCode.RATE_LIMITED

    def test_user_rate_limited(self):
        exc = _parse_error(self._make_error_body("userRateLimitExceeded"))
        assert isinstance(exc, RateLimitError)

    def test_comments_disabled(self):
        exc = _parse_error(self._make_error_body("commentsDisabled"))
        assert isinstance(exc, CommentsDisabledError)
        assert exc.code == YouTubeErrorCode.COMMENTS_DISABLED

    def test_video_not_found_maps_to_comments_disabled(self):
        exc = _parse_error(self._make_error_body("videoNotFound"))
        assert isinstance(exc, CommentsDisabledError)

    def test_401_unauthorized(self):
        exc = _parse_error(self._make_error_body("authError", code=401))
        assert exc.code == YouTubeErrorCode.UNAUTHORIZED

    def test_403_forbidden(self):
        exc = _parse_error(self._make_error_body("forbidden", code=403))
        assert exc.code == YouTubeErrorCode.FORBIDDEN

    def test_404_not_found(self):
        exc = _parse_error(self._make_error_body("notFound", code=404))
        assert exc.code == YouTubeErrorCode.NOT_FOUND

    def test_unknown_reason_returns_generic_error(self):
        exc = _parse_error(self._make_error_body("somethingWeird", code=500))
        assert isinstance(exc, YouTubeAPIError)
        assert exc.code == YouTubeErrorCode.UNKNOWN

    def test_malformed_response_body(self):
        exc = _parse_error({"unexpected": "structure"})
        assert isinstance(exc, YouTubeAPIError)

    def test_empty_errors_list(self):
        body = {"error": {"code": 400, "message": "Bad Request", "errors": []}}
        exc = _parse_error(body)
        assert isinstance(exc, YouTubeAPIError)


# ── YouTubeClient: get_channel_videos ─────────────────────────────────────────

class TestYouTubeClientGetChannelVideos:

    def _make_client(self) -> YouTubeClient:
        return YouTubeClient(source_id=uuid4(), user_id=uuid4())

    @pytest.mark.asyncio
    async def test_returns_items_and_next_page_token(self):
        mock_response = {
            "items": [{"id": {"videoId": "vid1"}}, {"id": {"videoId": "vid2"}}],
            "nextPageToken": "TOKEN_ABC",
        }
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response
            client = self._make_client()
            items, next_token = await client.get_channel_videos("UCxxxxxxxx", max_results=5)

        assert len(items) == 2
        assert next_token == "TOKEN_ABC"

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_items(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            items, next_token = await client.get_channel_videos("UCxxxxxxxx")

        assert items == []
        assert next_token is None

    @pytest.mark.asyncio
    async def test_page_token_passed_through(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            await client.get_channel_videos("UCxxxxxxxx", page_token="MY_TOKEN")

        call_kwargs = mock_call.call_args.kwargs
        assert call_kwargs["params"].get("pageToken") == "MY_TOKEN"

    @pytest.mark.asyncio
    async def test_order_param_passed_through(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            await client.get_channel_videos("UCxxxxxxxx", order="viewCount")

        call_kwargs = mock_call.call_args.kwargs
        assert call_kwargs["params"]["order"] == "viewCount"

    @pytest.mark.asyncio
    async def test_max_results_capped_at_50(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            await client.get_channel_videos("UCxxxxxxxx", max_results=200)

        call_kwargs = mock_call.call_args.kwargs
        assert call_kwargs["params"]["maxResults"] <= 50


# ── YouTubeClient: get_video_details ─────────────────────────────────────────

class TestYouTubeClientGetVideoDetails:

    def _make_client(self) -> YouTubeClient:
        return YouTubeClient(source_id=uuid4(), user_id=uuid4())

    @pytest.mark.asyncio
    async def test_returns_enriched_items(self):
        mock_response = {
            "items": [
                {"id": "vid1", "snippet": {"title": "Video 1"}, "statistics": {"viewCount": "100"}},
            ]
        }
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response
            client = self._make_client()
            items = await client.get_video_details(["vid1"])

        assert len(items) == 1
        assert items[0]["id"] == "vid1"

    @pytest.mark.asyncio
    async def test_batches_in_groups_of_5(self):
        """10 video IDs should trigger 2 API calls (batches of 5)."""
        video_ids = [f"vid{i}" for i in range(10)]
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": []}
            client = self._make_client()
            await client.get_video_details(video_ids)

        assert mock_call.call_count == 2

    @pytest.mark.asyncio
    async def test_empty_list_makes_no_calls(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            client = self._make_client()
            result = await client.get_video_details([])

        mock_call.assert_not_called()
        assert result == []


# ── YouTubeClient: get_comment_threads ────────────────────────────────────────

class TestYouTubeClientGetCommentThreads:

    def _make_client(self) -> YouTubeClient:
        return YouTubeClient(source_id=uuid4(), user_id=uuid4())

    @pytest.mark.asyncio
    async def test_returns_threads_and_next_token(self):
        mock_response = {
            "items": [{"id": "thread_1", "snippet": {}}],
            "nextPageToken": "NEXT",
        }
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response
            client = self._make_client()
            threads, next_token = await client.get_comment_threads("vid1")

        assert len(threads) == 1
        assert next_token == "NEXT"

    @pytest.mark.asyncio
    async def test_language_filter_passed_as_relevance_language(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            await client.get_comment_threads("vid1", language="de")

        call_kwargs = mock_call.call_args.kwargs
        assert call_kwargs["params"].get("relevanceLanguage") == "de"

    @pytest.mark.asyncio
    async def test_no_language_filter_omits_param(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            await client.get_comment_threads("vid1", language=None)

        call_kwargs = mock_call.call_args.kwargs
        assert "relevanceLanguage" not in call_kwargs["params"]

    @pytest.mark.asyncio
    async def test_max_results_capped_at_100(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": [], "nextPageToken": None}
            client = self._make_client()
            await client.get_comment_threads("vid1", max_results=9999)

        call_kwargs = mock_call.call_args.kwargs
        assert call_kwargs["params"]["maxResults"] <= 100


# ── YouTubeClient: get_channel_info ──────────────────────────────────────────

class TestYouTubeClientGetChannelInfo:

    def _make_client(self) -> YouTubeClient:
        return YouTubeClient(source_id=uuid4(), user_id=uuid4())

    @pytest.mark.asyncio
    async def test_returns_first_item(self):
        mock_response = {
            "items": [{"id": "UCxxxxxxxx", "snippet": {"title": "My Channel"}}]
        }
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response
            client = self._make_client()
            channel = await client.get_channel_info("UCxxxxxxxx")

        assert channel is not None
        assert channel["id"] == "UCxxxxxxxx"

    @pytest.mark.asyncio
    async def test_returns_none_when_no_items(self):
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = {"items": []}
            client = self._make_client()
            channel = await client.get_channel_info("UCxxxxxxxx")

        assert channel is None


# ── YouTubeClient: quota tracking ─────────────────────────────────────────────

class TestYouTubeClientQuotaTracking:

    @pytest.mark.asyncio
    async def test_quota_starts_at_zero(self):
        client = YouTubeClient(source_id=uuid4())
        assert client.quota.used == 0
        assert client.quota.calls == 0

    @pytest.mark.asyncio
    async def test_quota_increments_after_call(self):
        mock_response = {"items": [], "nextPageToken": None}
        with patch("app.ingestion.youtube_client._call_with_retry", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            async def side_effect(*args, **kwargs):
                kwargs["quota"].charge(kwargs["endpoint"])
                return mock_response

            mock_call.side_effect = side_effect
            client = YouTubeClient(source_id=uuid4())
            await client.get_channel_videos("UCxxxxxxxx")

        assert client.quota.calls >= 1
