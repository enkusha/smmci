"""
Unit tests for app/ingestion/normalizer.py
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.ingestion.normalizer import (
    _best_thumbnail,
    _clean_text,
    _infer_post_type,
    _parse_dt,
    _safe_int,
    normalize_comment_thread,
    normalize_search_item,
    normalize_video_item,
)


# ── _parse_dt ─────────────────────────────────────────────────────────────────

class TestParseDt:

    def test_valid_youtube_timestamp(self):
        dt = _parse_dt("2024-01-15T10:00:00Z")
        assert dt is not None
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 15

    def test_none_returns_none(self):
        assert _parse_dt(None) is None

    def test_empty_string_returns_none(self):
        assert _parse_dt("") is None

    def test_invalid_format_returns_none(self):
        assert _parse_dt("not-a-date") is None

    def test_result_is_timezone_aware(self):
        dt = _parse_dt("2024-06-01T12:00:00Z")
        assert dt.tzinfo is not None


# ── _safe_int ─────────────────────────────────────────────────────────────────

class TestSafeInt:

    def test_string_integer(self):
        assert _safe_int("1000000") == 1_000_000

    def test_actual_integer(self):
        assert _safe_int(42) == 42

    def test_none_returns_zero(self):
        assert _safe_int(None) == 0

    def test_empty_string_returns_zero(self):
        assert _safe_int("") == 0

    def test_non_numeric_string_returns_zero(self):
        assert _safe_int("not-a-number") == 0

    def test_zero_string(self):
        assert _safe_int("0") == 0

    def test_large_number(self):
        assert _safe_int("9999999999") == 9_999_999_999


# ── _clean_text ───────────────────────────────────────────────────────────────

class TestCleanText:

    def test_strips_html_tags(self):
        result = _clean_text("<b>Hello</b> <a href='#'>World</a>")
        assert "<b>" not in result
        assert "<a" not in result
        assert "Hello" in result
        assert "World" in result

    def test_normalises_whitespace(self):
        result = _clean_text("Hello   \t  World\n\nFoo")
        assert "  " not in result
        assert result == "Hello World Foo"

    def test_none_returns_none(self):
        assert _clean_text(None) is None

    def test_empty_string_returns_none(self):
        assert _clean_text("") is None

    def test_only_whitespace_returns_none(self):
        assert _clean_text("   \t\n  ") is None

    def test_plain_text_unchanged(self):
        result = _clean_text("Great video, keep it up!")
        assert result == "Great video, keep it up!"

    def test_nested_html_stripped(self):
        result = _clean_text("<div><p>Hello <span>World</span></p></div>")
        assert "Hello" in result
        assert "<" not in result


# ── _best_thumbnail ───────────────────────────────────────────────────────────

class TestBestThumbnail:

    def test_none_returns_none(self):
        assert _best_thumbnail(None) is None

    def test_empty_dict_returns_none(self):
        assert _best_thumbnail({}) is None

    def test_prefers_maxres(self):
        thumbs = {
            "default": {"url": "http://default.jpg"},
            "high":    {"url": "http://high.jpg"},
            "maxres":  {"url": "http://maxres.jpg"},
        }
        assert _best_thumbnail(thumbs) == "http://maxres.jpg"

    def test_falls_back_to_standard(self):
        thumbs = {
            "default":  {"url": "http://default.jpg"},
            "standard": {"url": "http://standard.jpg"},
        }
        assert _best_thumbnail(thumbs) == "http://standard.jpg"

    def test_falls_back_to_high(self):
        thumbs = {
            "default": {"url": "http://default.jpg"},
            "high":    {"url": "http://high.jpg"},
        }
        assert _best_thumbnail(thumbs) == "http://high.jpg"

    def test_falls_back_to_default(self):
        thumbs = {"default": {"url": "http://default.jpg"}}
        assert _best_thumbnail(thumbs) == "http://default.jpg"

    def test_skips_entry_with_no_url(self):
        thumbs = {
            "maxres":  {"url": ""},        # empty — should skip
            "default": {"url": "http://default.jpg"},
        }
        assert _best_thumbnail(thumbs) == "http://default.jpg"

    @pytest.mark.parametrize("key", ["maxres", "standard", "high", "medium", "default"])
    def test_each_size_works_alone(self, key):
        thumbs = {key: {"url": f"http://{key}.jpg"}}
        assert _best_thumbnail(thumbs) == f"http://{key}.jpg"


# ── _infer_post_type ──────────────────────────────────────────────────────────

class TestInferPostType:

    def test_none_snippet_returns_video(self):
        assert _infer_post_type(None) == "video"

    def test_empty_snippet_returns_video(self):
        assert _infer_post_type({}) == "video"

    def test_live_broadcast(self):
        assert _infer_post_type({"liveBroadcastContent": "live"}) == "live"

    def test_upcoming_broadcast(self):
        assert _infer_post_type({"liveBroadcastContent": "upcoming"}) == "live"

    def test_none_broadcast_returns_video(self):
        assert _infer_post_type({"liveBroadcastContent": "none"}) == "video"

    def test_missing_broadcast_field_returns_video(self):
        assert _infer_post_type({"title": "some video"}) == "video"


# ── normalize_video_item ──────────────────────────────────────────────────────

class TestNormalizeVideoItem:

    def _make_item(self, **overrides) -> dict:
        base = {
            "id": "dQw4w9WgXcQ",
            "snippet": {
                "title": "Test Video",
                "description": "A description",
                "publishedAt": "2024-01-15T10:00:00Z",
                "thumbnails": {
                    "high": {"url": "https://img.youtube.com/hq.jpg"}
                },
                "liveBroadcastContent": "none",
            },
            "statistics": {
                "viewCount": "1000000",
                "likeCount": "50000",
                "commentCount": "3000",
            },
        }
        base.update(overrides)
        return base

    def test_valid_full_item(self):
        source_id = uuid4()
        post = normalize_video_item(self._make_item(), source_id)
        assert post is not None
        assert post.platform_post_id == "dQw4w9WgXcQ"
        assert post.platform == "youtube"
        assert post.title == "Test Video"
        assert post.view_count == 1_000_000
        assert post.like_count == 50_000
        assert post.comment_count == 3_000
        assert post.source_id == source_id

    def test_missing_id_returns_none(self):
        item = self._make_item()
        del item["id"]
        assert normalize_video_item(item, uuid4()) is None

    def test_empty_id_returns_none(self):
        assert normalize_video_item(self._make_item(id=""), uuid4()) is None

    

    def test_missing_statistics_defaults_to_zero(self):
        item = self._make_item()
        del item["statistics"]
        post = normalize_video_item(item, uuid4())
        assert post.view_count == 0
        assert post.like_count == 0
        assert post.comment_count == 0

    def test_live_post_type(self):
        item = self._make_item()
        item["snippet"]["liveBroadcastContent"] = "live"
        assert normalize_video_item(item, uuid4()).post_type == "live"

    def test_thumbnail_prefers_maxres(self):
        item = self._make_item()
        item["snippet"]["thumbnails"] = {
            "maxres":  {"url": "https://img.youtube.com/maxres.jpg"},
            "default": {"url": "https://img.youtube.com/default.jpg"},
        }
        assert normalize_video_item(item, uuid4()).thumbnail_url == "https://img.youtube.com/maxres.jpg"

    def test_published_at_parsed(self):
        post = normalize_video_item(self._make_item(), uuid4())
        assert post.published_at is not None
        assert post.published_at.year == 2024

    def test_statistics_cast_to_int(self):
        """YouTube returns counts as strings — must become ints."""
        item = self._make_item()
        item["statistics"]["viewCount"] = "999"
        post = normalize_video_item(item, uuid4())
        assert isinstance(post.view_count, int)
        assert post.view_count == 999


# ── normalize_search_item ─────────────────────────────────────────────────────

class TestNormalizeSearchItem:

    def _make_search_item(self, **overrides) -> dict:
        base = {
            "id": {"kind": "youtube#video", "videoId": "abc123"},
            "snippet": {
                "title": "Search Result Video",
                "description": "Found via search",
                "publishedAt": "2024-03-01T08:00:00Z",
                "thumbnails": {
                    "default": {"url": "https://img.youtube.com/default.jpg"}
                },
                "liveBroadcastContent": "none",
            },
        }
        base.update(overrides)
        return base

    def test_valid_search_item(self):
        post = normalize_search_item(self._make_search_item(), uuid4())
        assert post is not None
        assert post.platform_post_id == "abc123"
        assert post.title == "Search Result Video"

    def test_missing_video_id_returns_none(self):
        item = self._make_search_item(id={"kind": "youtube#video"})  # no videoId
        assert normalize_search_item(item, uuid4()) is None

    def test_none_id_block_returns_none(self):
        assert normalize_search_item(self._make_search_item(id=None), uuid4()) is None

    def test_no_statistics_counts_are_zero(self):
        post = normalize_search_item(self._make_search_item(), uuid4())
        assert post.view_count == 0
        assert post.like_count == 0

    def test_missing_snippet_still_produces_post(self):
        item = self._make_search_item()
        del item["snippet"]
        post = normalize_search_item(item, uuid4())
        assert post is not None
        assert post.title is None


# ── normalize_comment_thread ──────────────────────────────────────────────────

class TestNormalizeCommentThread:

    def _make_thread(self, **overrides) -> dict:
        base = {
            "id": "thread_abc123",
            "snippet": {
                "videoId": "dQw4w9WgXcQ",
                "topLevelComment": {
                    "id": "comment_abc123",
                    "snippet": {
                        "textOriginal": "Great video, loved it!",
                        "textDisplay": "Great video, loved it!",
                        "authorDisplayName": "User One",
                        "authorChannelId": {"value": "UCxxxxxx"},
                        "likeCount": 5,
                        "publishedAt": "2024-01-16T08:00:00Z",
                    },
                },
                "totalReplyCount": 0,
                "canReply": True,
            },
        }
        base.update(overrides)
        return base

    def test_top_level_comment_returned(self):
        job_id = uuid4()
        comments = normalize_comment_thread(self._make_thread(), job_id)
        assert len(comments) == 1
        c = comments[0]
        assert c.youtube_comment_id == "comment_abc123"
        assert c.text_original == "Great video, loved it!"
        assert c.is_reply is False
        assert c.parent_comment_id is None
        assert c.job_id == job_id

    def test_author_fields_populated(self):
        comments = normalize_comment_thread(self._make_thread(), uuid4())
        c = comments[0]
        assert c.author_name == "User One"
        assert c.author_channel_id == "UCxxxxxx"

    def test_like_count_parsed(self):
        assert normalize_comment_thread(self._make_thread(), uuid4())[0].like_count == 5

    def test_reply_count_from_thread_snippet(self):
        thread = self._make_thread()
        thread["snippet"]["totalReplyCount"] = 3
        assert normalize_comment_thread(thread, uuid4())[0].reply_count == 3

    def test_empty_top_level_text_returns_empty_list(self):
        thread = self._make_thread()
        thread["snippet"]["topLevelComment"]["snippet"]["textOriginal"] = "   "
        thread["snippet"]["topLevelComment"]["snippet"]["textDisplay"] = ""
        assert normalize_comment_thread(thread, uuid4()) == []

    def test_inline_replies_included(self):
        thread = self._make_thread()
        thread["replies"] = {
            "comments": [
                {
                    "id": "reply_001",
                    "snippet": {
                        "textOriginal": "Thanks!",
                        "textDisplay": "Thanks!",
                        "authorDisplayName": "Author",
                        "authorChannelId": {"value": "UCauthor"},
                        "likeCount": 1,
                        "publishedAt": "2024-01-16T09:00:00Z",
                    },
                },
                {
                    "id": "reply_002",
                    "snippet": {
                        "textOriginal": "Great point!",
                        "textDisplay": "Great point!",
                        "authorDisplayName": "Fan",
                        "authorChannelId": {"value": "UCfan"},
                        "likeCount": 0,
                        "publishedAt": "2024-01-16T10:00:00Z",
                    },
                },
            ]
        }
        comments = normalize_comment_thread(thread, uuid4())
        assert len(comments) == 3  # 1 top-level + 2 replies
        replies = [c for c in comments if c.is_reply]
        assert len(replies) == 2
        assert all(r.parent_comment_id == "comment_abc123" for r in replies)

    def test_empty_reply_text_skipped(self):
        thread = self._make_thread()
        thread["replies"] = {
            "comments": [{
                "id": "reply_empty",
                "snippet": {
                    "textOriginal": "   ",
                    "textDisplay": "",
                    "authorDisplayName": "Ghost",
                    "likeCount": 0,
                    "publishedAt": "2024-01-17T00:00:00Z",
                },
            }]
        }
        comments = normalize_comment_thread(thread, uuid4())
        assert len(comments) == 1  # empty reply skipped

    def test_author_channel_id_extracted_from_dict(self):
        thread = self._make_thread()
        thread["snippet"]["topLevelComment"]["snippet"]["authorChannelId"] = {"value": "UCspecific"}
        assert normalize_comment_thread(thread, uuid4())[0].author_channel_id == "UCspecific"

    def test_author_channel_id_none_when_missing(self):
        thread = self._make_thread()
        del thread["snippet"]["topLevelComment"]["snippet"]["authorChannelId"]
        assert normalize_comment_thread(thread, uuid4())[0].author_channel_id is None

    def test_text_cleaned_strips_html(self):
        thread = self._make_thread()
        thread["snippet"]["topLevelComment"]["snippet"]["textDisplay"] = "<b>Bold</b> text"
        assert normalize_comment_thread(thread, uuid4())[0].text_cleaned == "Bold text"

    def test_published_at_parsed(self):
        comments = normalize_comment_thread(self._make_thread(), uuid4())
        assert comments[0].published_at is not None
        assert comments[0].published_at.year == 2024

    def test_falls_back_to_text_display_when_original_missing(self):
        thread = self._make_thread()
        del thread["snippet"]["topLevelComment"]["snippet"]["textOriginal"]
        thread["snippet"]["topLevelComment"]["snippet"]["textDisplay"] = "Display only"
        comments = normalize_comment_thread(thread, uuid4())
        assert len(comments) == 1
        assert comments[0].text_original == "Display only"

    def test_thread_id_used_as_fallback_comment_id(self):
        thread = self._make_thread()
        del thread["snippet"]["topLevelComment"]["id"]
        assert normalize_comment_thread(thread, uuid4())[0].youtube_comment_id == "thread_abc123"
