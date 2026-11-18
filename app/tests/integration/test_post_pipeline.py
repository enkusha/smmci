"""
Integration tests for app/ingestion/post_pipeline.py
Mocks DB layer and YouTube client — tests orchestration logic only.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.ingestion.post_pipeline import run_post_ingestion
from app.ingestion.youtube_client import (
    QuotaExceededError,
    RateLimitError,
    YouTubeAPIError,
    YouTubeErrorCode,
)
from app.models.ingestion_models import VideoIngestionConfig


REPO = "app.ingestion.post_pipeline"


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def config() -> VideoIngestionConfig:
    return VideoIngestionConfig(
        source_id=uuid4(),
        channel_id="UCxxxxxxxx",
        max_videos=5,
        fetch_stats=True,
    )


def _make_search_item(video_id: str = "vid1") -> dict:
    return {
        "id": {"kind": "youtube#video", "videoId": video_id},
        "snippet": {
            "title": f"Video {video_id}",
            "description": "desc",
            "publishedAt": "2024-01-01T00:00:00Z",
            "thumbnails": {"default": {"url": "http://thumb.jpg"}},
            "liveBroadcastContent": "none",
        },
    }


def _make_video_item(video_id: str = "vid1") -> dict:
    return {
        "id": video_id,
        "snippet": {
            "title": f"Video {video_id}",
            "description": "desc",
            "publishedAt": "2024-01-01T00:00:00Z",
            "thumbnails": {"default": {"url": "http://thumb.jpg"}},
            "liveBroadcastContent": "none",
        },
        "statistics": {
            "viewCount": "1000",
            "likeCount": "50",
            "commentCount": "10",
        },
    }


# ── Happy path ────────────────────────────────────────────────────────────────

class TestPostPipelineSuccess:

    @pytest.mark.asyncio
    async def test_basic_run_returns_success(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=2)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=101, calls=2)
            instance.get_channel_videos = AsyncMock(
                return_value=([_make_search_item("v1"), _make_search_item("v2")], None)
            )
            instance.get_video_details = AsyncMock(
                return_value=[_make_video_item("v1"), _make_video_item("v2")]
            )

            result = await run_post_ingestion(config, user_id=uuid4())

        assert result.success is True
        assert result.items_saved == 2

    @pytest.mark.asyncio
    async def test_cursor_cleared_on_success(self, config):
        mock_clear = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", mock_clear),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=0)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_channel_videos = AsyncMock(return_value=([], None))
            instance.get_video_details = AsyncMock(return_value=[])

            await run_post_ingestion(config, user_id=uuid4())

        mock_clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_stats_uses_search_items_directly(self, config):
        config.fetch_stats = False
        mock_upsert = AsyncMock(return_value=1)

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", mock_upsert),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=100, calls=1)
            instance.get_channel_videos = AsyncMock(
                return_value=([_make_search_item("v1")], None)
            )
            # get_video_details should NOT be called
            instance.get_video_details = AsyncMock(return_value=[])

            await run_post_ingestion(config, user_id=uuid4())

        instance.get_video_details.assert_not_called()

    @pytest.mark.asyncio
    async def test_stops_when_no_next_page_token(self, config):
        """Pipeline should not loop when nextPageToken is None."""
        call_count = 0

        async def mock_search(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return ([_make_search_item(f"v{call_count}")], None)  # None stops loop

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=1)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=100, calls=1)
            instance.get_channel_videos = AsyncMock(side_effect=mock_search)
            instance.get_video_details = AsyncMock(return_value=[_make_video_item("v1")])

            await run_post_ingestion(config, user_id=uuid4())

        assert call_count == 1  # only one page fetched


# ── max_videos_total (dual-order) mode ───────────────────────────────────────

class TestPostPipelineMaxVideosTotal:

    @pytest.mark.asyncio
    async def test_dual_order_deduplicates_results(self):
        config = VideoIngestionConfig(
            source_id=uuid4(),
            channel_id="UCxxxxxxxx",
            max_videos=5,
            max_videos_total=3,
            fetch_stats=True,
        )

        # Both orders return the same video — should be deduplicated
        shared_item = _make_search_item("shared_vid")
        mock_upsert = AsyncMock(return_value=1)

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", mock_upsert),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=200, calls=2)
            instance.get_channel_videos = AsyncMock(
                return_value=([shared_item], None)
            )
            instance.get_video_details = AsyncMock(
                return_value=[_make_video_item("shared_vid")]
            )

            result = await run_post_ingestion(config, user_id=uuid4())

        # upsert_posts should be called with deduplicated posts
        upserted = mock_upsert.call_args[0][0]
        ids = [p.platform_post_id for p in upserted]
        assert len(ids) == len(set(ids)), "Duplicate video IDs should be deduplicated"


# ── Error handling ────────────────────────────────────────────────────────────

class TestPostPipelineErrors:

    @pytest.mark.asyncio
    async def test_quota_exceeded_returns_partial_failure(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=0)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=100, calls=1)
            instance.get_channel_videos = AsyncMock(
                side_effect=QuotaExceededError(YouTubeErrorCode.QUOTA_EXCEEDED, "Quota exceeded")
            )

            result = await run_post_ingestion(config, user_id=uuid4())

        assert result.success is False
        assert result.partial is True
        assert result.error_code == YouTubeErrorCode.QUOTA_EXCEEDED.value

    @pytest.mark.asyncio
    async def test_rate_limited_returns_failure(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=0)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=100, calls=1)
            instance.get_channel_videos = AsyncMock(
                side_effect=RateLimitError(YouTubeErrorCode.RATE_LIMITED, "Rate limited")
            )

            result = await run_post_ingestion(config, user_id=uuid4())

        assert result.success is False
        assert result.error_code == YouTubeErrorCode.RATE_LIMITED.value

    @pytest.mark.asyncio
    async def test_unexpected_error_returns_internal_error(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=0)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_channel_videos = AsyncMock(
                side_effect=RuntimeError("DB connection lost")
            )

            result = await run_post_ingestion(config, user_id=uuid4())

        assert result.success is False
        assert result.error_code == "internal_error"

    @pytest.mark.asyncio
    async def test_finish_job_log_always_called_even_on_error(self, config):
        mock_finish = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", mock_finish),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.upsert_posts", AsyncMock(return_value=0)),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_channel_videos = AsyncMock(side_effect=RuntimeError("boom"))

            await run_post_ingestion(config, user_id=uuid4())

        mock_finish.assert_called_once()
