"""
Unit tests for app/models/ingestion_models.py
"""
import pytest
from uuid import uuid4
from datetime import datetime, timezone
from pydantic import ValidationError

from app.models.ingestion_models import (
    RawYouTubeThumbnail,
    RawYouTubeThumbnails,
    RawVideoSnippet,
    RawVideoStatistics,
    RawVideoItem,
    RawSearchItem,
    RawCommentSnippet,
    RawCommentThreadSnippet,
    RawCommentThreadItem,
    Post,
    Comment,
    VideoIngestionConfig,
    CommentIngestionConfig,
    IngestionResult,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def now():
    return datetime.now(timezone.utc)


def make_post(**overrides) -> dict:
    base = {
        "source_id": uuid4(),
        "platform_post_id": "dQw4w9WgXcQ",
    }
    return {**base, **overrides}


def make_comment(**overrides) -> dict:
    base = {
        "job_id": uuid4(),
        "youtube_comment_id": "comment_abc123",
        "text_original": "This is a great video!",
    }
    return {**base, **overrides}


# ── RawYouTubeThumbnail ───────────────────────────────────────────────────────

class TestRawYouTubeThumbnail:

    def test_url_only(self):
        thumb = RawYouTubeThumbnail(url="https://img.youtube.com/thumb.jpg")
        assert thumb.url == "https://img.youtube.com/thumb.jpg"
        assert thumb.width is None
        assert thumb.height is None

    def test_full_thumbnail(self):
        thumb = RawYouTubeThumbnail(url="https://img.youtube.com/thumb.jpg", width=480, height=360)
        assert thumb.width == 480

    def test_missing_url_raises(self):
        with pytest.raises(ValidationError):
            RawYouTubeThumbnail()


# ── RawYouTubeThumbnails ──────────────────────────────────────────────────────

class TestRawYouTubeThumbnails:

    def test_all_fields_optional(self):
        thumbs = RawYouTubeThumbnails()
        assert thumbs.default is None
        assert thumbs.maxres is None

    def test_partial_thumbnails(self):
        thumbs = RawYouTubeThumbnails(
            default=RawYouTubeThumbnail(url="https://img.youtube.com/default.jpg"),
            high=RawYouTubeThumbnail(url="https://img.youtube.com/hq.jpg", width=480, height=360),
        )
        assert thumbs.default.url is not None
        assert thumbs.medium is None

    def test_all_thumbnail_sizes(self):
        url = "https://img.youtube.com/x.jpg"
        thumbs = RawYouTubeThumbnails(
            default=RawYouTubeThumbnail(url=url),
            medium=RawYouTubeThumbnail(url=url),
            high=RawYouTubeThumbnail(url=url),
            standard=RawYouTubeThumbnail(url=url),
            maxres=RawYouTubeThumbnail(url=url),
        )
        assert thumbs.maxres.url == url


# ── RawVideoSnippet ───────────────────────────────────────────────────────────

class TestRawVideoSnippet:

    def test_all_fields_optional(self):
        snippet = RawVideoSnippet()
        assert snippet.title is None
        assert snippet.liveBroadcastContent is None

    def test_full_snippet(self):
        snippet = RawVideoSnippet(
            title="My Video",
            description="A description",
            publishedAt="2024-01-15T10:00:00Z",
            liveBroadcastContent="none",
        )
        assert snippet.title == "My Video"
        assert snippet.liveBroadcastContent == "none"

    @pytest.mark.parametrize("broadcast", ["none", "live", "upcoming"])
    def test_live_broadcast_content_values(self, broadcast):
        snippet = RawVideoSnippet(liveBroadcastContent=broadcast)
        assert snippet.liveBroadcastContent == broadcast


# ── RawVideoStatistics ────────────────────────────────────────────────────────

class TestRawVideoStatistics:

    def test_all_fields_optional(self):
        stats = RawVideoStatistics()
        assert stats.viewCount is None

    def test_counts_are_strings(self):
        """YouTube API returns counts as strings, not ints."""
        stats = RawVideoStatistics(viewCount="1000000", likeCount="50000", commentCount="3000")
        assert isinstance(stats.viewCount, str)
        assert stats.viewCount == "1000000"

    def test_partial_stats(self):
        stats = RawVideoStatistics(viewCount="500")
        assert stats.likeCount is None


# ── RawVideoItem ──────────────────────────────────────────────────────────────

class TestRawVideoItem:

    def test_id_is_required(self):
        with pytest.raises(ValidationError):
            RawVideoItem()

    def test_snippet_and_stats_optional(self):
        item = RawVideoItem(id="dQw4w9WgXcQ")
        assert item.snippet is None
        assert item.statistics is None

    def test_full_video_item(self):
        item = RawVideoItem(
            id="dQw4w9WgXcQ",
            snippet=RawVideoSnippet(title="Test Video"),
            statistics=RawVideoStatistics(viewCount="100"),
        )
        assert item.snippet.title == "Test Video"
        assert item.statistics.viewCount == "100"


# ── RawSearchItem ─────────────────────────────────────────────────────────────

class TestRawSearchItem:

    def test_all_fields_optional(self):
        item = RawSearchItem()
        assert item.id is None
        assert item.snippet is None

    def test_id_is_dict(self):
        item = RawSearchItem(id={"kind": "youtube#video", "videoId": "abc123"})
        assert item.id["videoId"] == "abc123"

    def test_video_id_extraction_from_dict(self):
        item = RawSearchItem(id={"kind": "youtube#video", "videoId": "xyz789"})
        assert item.id.get("videoId") == "xyz789"


# ── RawCommentSnippet ─────────────────────────────────────────────────────────

class TestRawCommentSnippet:

    def test_all_fields_optional(self):
        snippet = RawCommentSnippet()
        assert snippet.textOriginal is None
        assert snippet.likeCount is None

    def test_full_comment_snippet(self):
        snippet = RawCommentSnippet(
            textOriginal="Great video!",
            textDisplay="Great video!",
            authorDisplayName="User One",
            authorChannelId={"value": "UCxxxxxx"},
            likeCount=5,
            publishedAt="2024-01-16T08:00:00Z",
        )
        assert snippet.authorDisplayName == "User One"
        assert snippet.likeCount == 5

    def test_like_count_is_int(self):
        snippet = RawCommentSnippet(likeCount=10)
        assert isinstance(snippet.likeCount, int)


# ── Post ──────────────────────────────────────────────────────────────────────

class TestPost:

    def test_required_fields_only(self):
        post = Post(**make_post())
        assert post.platform == "youtube"
        assert post.post_type == "video"
        assert post.view_count == 0
        assert post.like_count == 0
        assert post.comment_count == 0

    def test_missing_source_id_raises(self):
        with pytest.raises(ValidationError):
            Post(platform_post_id="abc123")

    def test_missing_platform_post_id_raises(self):
        with pytest.raises(ValidationError):
            Post(source_id=uuid4())

    def test_optional_fields_can_be_set(self):
        post = Post(
            **make_post(
                title="My Video",
                description="Description",
                thumbnail_url="https://img.youtube.com/thumb.jpg",
                view_count=10000,
                like_count=500,
                comment_count=100,
            )
        )
        assert post.title == "My Video"
        assert post.view_count == 10000

    def test_default_platform_is_youtube(self):
        post = Post(**make_post())
        assert post.platform == "youtube"

    def test_default_post_type_is_video(self):
        post = Post(**make_post())
        assert post.post_type == "video"

    @pytest.mark.parametrize("post_type", ["video", "short", "live"])
    def test_post_types(self, post_type):
        post = Post(**make_post(post_type=post_type))
        assert post.post_type == post_type

    def test_counts_default_to_zero(self):
        post = Post(**make_post())
        assert post.view_count == 0
        assert post.like_count == 0
        assert post.comment_count == 0


# ── Comment ───────────────────────────────────────────────────────────────────

class TestComment:

    def test_required_fields_only(self):
        comment = Comment(**make_comment())
        assert comment.text_original == "This is a great video!"
        assert comment.like_count == 0
        assert comment.is_reply is False
        assert comment.is_spam is False
        assert comment.spam_score == 0.0

    def test_missing_text_original_raises(self):
        with pytest.raises(ValidationError):
            Comment(job_id=uuid4(), youtube_comment_id="c123")

    def test_missing_job_id_raises(self):
        with pytest.raises(ValidationError):
            Comment(youtube_comment_id="c123", text_original="text")

    def test_missing_comment_id_raises(self):
        with pytest.raises(ValidationError):
            Comment(job_id=uuid4(), text_original="text")

    def test_optional_sentiment_fields(self):
        comment = Comment(
            **make_comment(
                sentiment_label="positive",
                sentiment_score=0.95,
                sentiment_confidence=0.88,
            )
        )
        assert comment.sentiment_label == "positive"
        assert comment.sentiment_score == 0.95

    def test_optional_nlp_fields_are_none_by_default(self):
        comment = Comment(**make_comment())
        assert comment.detected_language is None
        assert comment.sentiment_label is None
        assert comment.topics is None
        assert comment.aspect_scores is None

    def test_topics_is_list_of_strings(self):
        comment = Comment(**make_comment(topics=["pricing", "quality", "delivery"]))
        assert len(comment.topics) == 3
        assert "pricing" in comment.topics

    def test_aspect_scores_is_list_of_dicts(self):
        scores = [{"aspect": "audio", "score": 0.9}, {"aspect": "video", "score": 0.7}]
        comment = Comment(**make_comment(aspect_scores=scores))
        assert comment.aspect_scores[0]["aspect"] == "audio"

    def test_is_reply_defaults_false(self):
        comment = Comment(**make_comment())
        assert comment.is_reply is False

    def test_is_reply_with_parent_id(self):
        comment = Comment(**make_comment(is_reply=True, parent_comment_id="parent_abc"))
        assert comment.is_reply is True
        assert comment.parent_comment_id == "parent_abc"

    def test_spam_defaults(self):
        comment = Comment(**make_comment())
        assert comment.is_spam is False
        assert comment.spam_score == 0.0

    def test_spam_flagged(self):
        comment = Comment(**make_comment(is_spam=True, spam_score=0.97))
        assert comment.is_spam is True
        assert comment.spam_score == 0.97


# ── VideoIngestionConfig ──────────────────────────────────────────────────────

class TestVideoIngestionConfig:

    def test_valid_config(self):
        config = VideoIngestionConfig(source_id=uuid4(), channel_id="UCxxxxxxxx")
        assert config.max_videos == 5
        assert config.fetch_stats is True
        assert config.max_videos_total is None

    def test_missing_source_id_raises(self):
        with pytest.raises(ValidationError):
            VideoIngestionConfig(channel_id="UCxxxxxxxx")

    def test_missing_channel_id_raises(self):
        with pytest.raises(ValidationError):
            VideoIngestionConfig(source_id=uuid4())

    def test_custom_limits(self):
        config = VideoIngestionConfig(
            source_id=uuid4(),
            channel_id="UCxxxxxxxx",
            max_videos=20,
            max_videos_total=100,
            fetch_stats=False,
        )
        assert config.max_videos == 20
        assert config.max_videos_total == 100
        assert config.fetch_stats is False


# ── CommentIngestionConfig ────────────────────────────────────────────────────

class TestCommentIngestionConfig:

    def test_valid_config(self):
        config = CommentIngestionConfig(
            source_id=uuid4(),
            job_id=uuid4(),
            video_id="dQw4w9WgXcQ",
        )
        assert config.max_comments == 50
        assert config.language_filter is None
        assert config.post_id is None

    def test_missing_source_id_raises(self):
        with pytest.raises(ValidationError):
            CommentIngestionConfig(job_id=uuid4(), video_id="dQw4w9WgXcQ")

    def test_missing_job_id_raises(self):
        with pytest.raises(ValidationError):
            CommentIngestionConfig(source_id=uuid4(), video_id="dQw4w9WgXcQ")

    def test_language_filter(self):
        config = CommentIngestionConfig(
            source_id=uuid4(), job_id=uuid4(), video_id="abc", language_filter="en"
        )
        assert config.language_filter == "en"

    def test_post_id_optional(self):
        post_id = uuid4()
        config = CommentIngestionConfig(
            source_id=uuid4(), job_id=uuid4(), video_id="abc", post_id=post_id
        )
        assert config.post_id == post_id


# ── IngestionResult ───────────────────────────────────────────────────────────

class TestIngestionResult:

    def test_success_result_defaults(self):
        result = IngestionResult(success=True)
        assert result.items_fetched == 0
        assert result.items_saved == 0
        assert result.api_calls_made == 0
        assert result.quota_units_used == 0
        assert result.partial is False
        assert result.error_code is None
        assert result.error_message is None

    def test_failure_result(self):
        result = IngestionResult(
            success=False,
            error_code="QUOTA_EXCEEDED",
            error_message="YouTube API quota exceeded.",
        )
        assert result.success is False
        assert result.error_code == "QUOTA_EXCEEDED"

    def test_partial_result(self):
        result = IngestionResult(
            success=True,
            items_fetched=30,
            items_saved=25,
            partial=True,
        )
        assert result.partial is True
        assert result.items_fetched == 30
        assert result.items_saved == 25

    def test_full_result(self):
        result = IngestionResult(
            success=True,
            items_fetched=50,
            items_saved=50,
            api_calls_made=10,
            quota_units_used=200,
        )
        assert result.api_calls_made == 10
        assert result.quota_units_used == 200

    def test_missing_success_raises(self):
        with pytest.raises(ValidationError):
            IngestionResult()
