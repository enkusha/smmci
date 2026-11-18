"""
Strategy: mock the DB layer (ingestion_repository) and YouTube API client
so we test orchestration logic — looping, cursor save/clear, error handling,
result aggregation — without a real DB or network.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.ingestion.comment_pipeline import run_comment_ingestion
from app.ingestion.youtube_client import (
    CommentsDisabledError,
    QuotaExceededError,
    RateLimitError,
    YouTubeAPIError,
    YouTubeErrorCode,
)
from app.models.ingestion_models import CommentIngestionConfig, IngestionResult


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def config() -> CommentIngestionConfig:
    return CommentIngestionConfig(
        source_id=uuid4(),
        job_id=uuid4(),
        video_id="dQw4w9WgXcQ",
        max_comments=10,
    )


def _make_thread(comment_id: str = "c1", text: str = "Great!") -> dict:
    return {
        "id": f"thread_{comment_id}",
        "snippet": {
            "videoId": "dQw4w9WgXcQ",
            "topLevelComment": {
                "id": comment_id,
                "snippet": {
                    "textOriginal": text,
                    "textDisplay": text,
                    "authorDisplayName": "User",
                    "authorChannelId": {"value": "UCxxx"},
                    "likeCount": 0,
                    "publishedAt": "2024-01-16T08:00:00Z",
                },
            },
            "totalReplyCount": 0,
        },
    }


# ── Patch targets ─────────────────────────────────────────────────────────────

REPO = "app.ingestion.comment_pipeline"


def _base_patches(
    threads=None,
    next_token=None,
    saved=1,
    cursor=(None, 0),
    aspect_rows=None,
):
    """Return a dict of patch targets → mock return values."""
    return {
        f"{REPO}.create_job_log": AsyncMock(return_value=uuid4()),
        f"{REPO}.finish_job_log": AsyncMock(),
        f"{REPO}.get_cursor": AsyncMock(return_value=cursor),
        f"{REPO}.save_cursor": AsyncMock(),
        f"{REPO}.clear_cursor": AsyncMock(),
        f"{REPO}.bulk_insert_comments": AsyncMock(return_value=saved),
        f"{REPO}.mark_post_comments_ingested": AsyncMock(),
        f"{REPO}.fetch": AsyncMock(return_value=aspect_rows or []),
        f"{REPO}._update_job_aggregates": AsyncMock(),
    }


# ── Happy path ────────────────────────────────────────────────────────────────

class TestCommentPipelineSuccess:

    @pytest.mark.asyncio
    async def test_single_page_returns_success(self, config):
        patches = _base_patches(threads=[_make_thread()], saved=1)

        with (
            patch(f"{REPO}.create_job_log", patches[f"{REPO}.create_job_log"]),
            patch(f"{REPO}.finish_job_log", patches[f"{REPO}.finish_job_log"]),
            patch(f"{REPO}.get_cursor", patches[f"{REPO}.get_cursor"]),
            patch(f"{REPO}.save_cursor", patches[f"{REPO}.save_cursor"]),
            patch(f"{REPO}.clear_cursor", patches[f"{REPO}.clear_cursor"]),
            patch(f"{REPO}.bulk_insert_comments", patches[f"{REPO}.bulk_insert_comments"]),
            patch(f"{REPO}.mark_post_comments_ingested", patches[f"{REPO}.mark_post_comments_ingested"]),
            patch(f"{REPO}.fetch", patches[f"{REPO}.fetch"]),
            patch(f"{REPO}._update_job_aggregates", patches[f"{REPO}._update_job_aggregates"]),
            patch(f"{REPO}.get_text_processing_pipeline") as mock_tp_getter,
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            mock_tp = MagicMock()
            mock_tp.process_and_cluster_batch.return_value = [{
                "clean_text": "Great!", "language": "en", "is_spam": False,
                "spam_score": 0.0, "topic_keywords": [],
                "sentiment": {"overall_label": "positive", "overall_confidence": 0.9, "aspects": []},
            }]
            mock_tp_getter.return_value = mock_tp

            instance = MockClient.return_value
            instance.quota = MagicMock(used=1, calls=1)
            instance.get_comment_threads = AsyncMock(
                return_value=([_make_thread()], None)  # None = no next page
            )

            result = await run_comment_ingestion(config, user_id=uuid4())

        assert result.success is True
        assert result.items_fetched == 1
        assert result.items_saved == 1

    @pytest.mark.asyncio
    async def test_cursor_cleared_on_success(self, config):
        patches = _base_patches()
        mock_clear = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", mock_clear),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline") as mock_tp_getter,
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            mock_tp_getter.return_value = MagicMock()
            mock_tp_getter.return_value.process_and_cluster_batch.return_value = []

            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_comment_threads = AsyncMock(return_value=([], None))

            await run_comment_ingestion(config, user_id=uuid4())

        mock_clear.assert_called_once()

    @pytest.mark.asyncio
    async def test_post_marked_ingested_when_post_id_given(self, config):
        mock_mark = AsyncMock()
        post_id = uuid4()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", mock_mark),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline") as mock_tp_getter,
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            mock_tp_getter.return_value = MagicMock()
            mock_tp_getter.return_value.process_and_cluster_batch.return_value = []
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_comment_threads = AsyncMock(return_value=([], None))

            await run_comment_ingestion(config, user_id=uuid4(), post_id=post_id)

        mock_mark.assert_called_once_with(post_id)

    @pytest.mark.asyncio
    async def test_aggregates_updated_on_success(self, config):
        mock_agg = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", mock_agg),
            patch(f"{REPO}.get_text_processing_pipeline") as mock_tp_getter,
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            mock_tp_getter.return_value = MagicMock()
            mock_tp_getter.return_value.process_and_cluster_batch.return_value = []
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_comment_threads = AsyncMock(return_value=([], None))

            await run_comment_ingestion(config, user_id=uuid4())

        mock_agg.assert_called_once_with(config.job_id)


# ── Error handling ────────────────────────────────────────────────────────────

class TestCommentPipelineErrors:

    def _common_patches(self, mock_client_instance):
        return {
            f"{REPO}.create_job_log": AsyncMock(return_value=uuid4()),
            f"{REPO}.finish_job_log": AsyncMock(),
            f"{REPO}.get_cursor": AsyncMock(return_value=(None, 0)),
            f"{REPO}.save_cursor": AsyncMock(),
            f"{REPO}.clear_cursor": AsyncMock(),
            f"{REPO}.bulk_insert_comments": AsyncMock(return_value=0),
            f"{REPO}.mark_post_comments_ingested": AsyncMock(),
            f"{REPO}.fetch": AsyncMock(return_value=[]),
            f"{REPO}._update_job_aggregates": AsyncMock(),
        }

    @pytest.mark.asyncio
    async def test_comments_disabled_returns_success_with_error_code(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline"),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=1, calls=1)
            instance.get_comment_threads = AsyncMock(
                side_effect=CommentsDisabledError(
                    YouTubeErrorCode.COMMENTS_DISABLED, "Comments disabled"
                )
            )
            result = await run_comment_ingestion(config, user_id=uuid4())

        assert result.success is True  # treated as success — skip and move on
        assert result.error_code == "commentsDisabled"

    @pytest.mark.asyncio
    async def test_quota_exceeded_returns_failure_with_partial(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline"),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=100, calls=1)
            instance.get_comment_threads = AsyncMock(
                side_effect=QuotaExceededError(
                    YouTubeErrorCode.QUOTA_EXCEEDED, "Quota exceeded"
                )
            )
            result = await run_comment_ingestion(config, user_id=uuid4())

        assert result.success is False
        assert result.partial is True
        assert result.error_code == YouTubeErrorCode.QUOTA_EXCEEDED.value

    @pytest.mark.asyncio
    async def test_rate_limit_returns_failure(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline"),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=1, calls=1)
            instance.get_comment_threads = AsyncMock(
                side_effect=RateLimitError(
                    YouTubeErrorCode.RATE_LIMITED, "Rate limited"
                )
            )
            result = await run_comment_ingestion(config, user_id=uuid4())

        assert result.success is False
        assert result.error_code == YouTubeErrorCode.RATE_LIMITED.value

    @pytest.mark.asyncio
    async def test_unexpected_exception_returns_internal_error(self, config):
        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline"),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_comment_threads = AsyncMock(
                side_effect=RuntimeError("Something exploded")
            )
            result = await run_comment_ingestion(config, user_id=uuid4())

        assert result.success is False
        assert result.error_code == "internal_error"
        assert "Something exploded" in result.error_message

    @pytest.mark.asyncio
    async def test_finish_job_log_always_called(self, config):
        """finish_job_log must be called even when an exception is raised."""
        mock_finish = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", mock_finish),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", AsyncMock()),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=0)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline"),
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            instance = MockClient.return_value
            instance.quota = MagicMock(used=0, calls=0)
            instance.get_comment_threads = AsyncMock(
                side_effect=RuntimeError("Crash!")
            )
            await run_comment_ingestion(config, user_id=uuid4())

        mock_finish.assert_called_once()


# ── Cursor / resume behaviour ─────────────────────────────────────────────────

class TestCommentPipelineCursor:

    @pytest.mark.asyncio
    async def test_resumes_from_existing_cursor(self, config):
        """already_fetched=5 means we start counting from 5."""
        mock_save = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=("RESUME_TOKEN", 5))),
            patch(f"{REPO}.save_cursor", mock_save),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=1)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline") as mock_tp_getter,
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            mock_tp = MagicMock()
            mock_tp.process_and_cluster_batch.return_value = [{
                "clean_text": "ok", "language": "en", "is_spam": False,
                "spam_score": 0.0, "topic_keywords": [],
                "sentiment": {"overall_label": "neutral", "overall_confidence": 0.5, "aspects": []},
            }]
            mock_tp_getter.return_value = mock_tp
            instance = MockClient.return_value
            instance.quota = MagicMock(used=1, calls=1)
            # Return 1 thread then stop
            instance.get_comment_threads = AsyncMock(
                return_value=([_make_thread()], None)
            )

            result = await run_comment_ingestion(config, user_id=uuid4())

        # Should have fetched 1 new + 5 already = 6 total
        assert result.items_fetched == 6

    @pytest.mark.asyncio
    async def test_cursor_saved_after_each_page(self, config):
        mock_save = AsyncMock()

        with (
            patch(f"{REPO}.create_job_log", AsyncMock(return_value=uuid4())),
            patch(f"{REPO}.finish_job_log", AsyncMock()),
            patch(f"{REPO}.get_cursor", AsyncMock(return_value=(None, 0))),
            patch(f"{REPO}.save_cursor", mock_save),
            patch(f"{REPO}.clear_cursor", AsyncMock()),
            patch(f"{REPO}.bulk_insert_comments", AsyncMock(return_value=1)),
            patch(f"{REPO}.mark_post_comments_ingested", AsyncMock()),
            patch(f"{REPO}.fetch", AsyncMock(return_value=[])),
            patch(f"{REPO}._update_job_aggregates", AsyncMock()),
            patch(f"{REPO}.get_text_processing_pipeline") as mock_tp_getter,
            patch(f"{REPO}.YouTubeClient") as MockClient,
        ):
            mock_tp = MagicMock()
            mock_tp.process_and_cluster_batch.return_value = [{
                "clean_text": "ok", "language": "en", "is_spam": False,
                "spam_score": 0.0, "topic_keywords": [],
                "sentiment": {"overall_label": "neutral", "overall_confidence": 0.5, "aspects": []},
            }]
            mock_tp_getter.return_value = mock_tp
            instance = MockClient.return_value
            instance.quota = MagicMock(used=1, calls=1)
            instance.get_comment_threads = AsyncMock(return_value=([_make_thread()], None))

            await run_comment_ingestion(config, user_id=uuid4())

        mock_save.assert_called()
