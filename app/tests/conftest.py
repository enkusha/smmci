"""
Shared pytest fixtures for all test levels (unit, integration, e2e).
"""
import pytest
from uuid import uuid4
from datetime import datetime, timezone


# ── Reusable factory helpers ──────────────────────────────────────────────────

@pytest.fixture
def make_uuid():
    """Return a fresh UUID4 each call."""
    return lambda: uuid4()


@pytest.fixture
def now():
    return datetime.now(timezone.utc)


# ── Auth fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def valid_register_payload():
    return {
        "email": "test@example.com",
        "password": "Tq7#vLm2pXw9",
        "display_name": "Test User",
        "accept_terms": True,
    }


@pytest.fixture
def valid_login_payload():
    return {
        "email": "test@example.com",
        "password": "Tq7#vLm2pXw9",
    }


# ── Workspace fixtures ────────────────────────────────────────────────────────

@pytest.fixture
def valid_workspace_payload():
    return {"name": "My Workspace", "description": "A test workspace"}


@pytest.fixture
def valid_source_payload():
    return {
        "channel_url": "https://youtube.com/@testchannel",
        "platform": "youtube",
        "ingest_interval_hours": 12,
        "max_videos_per_run": 10,
        "max_comments_per_video": 100,
    }


# ── Ingestion fixtures ────────────────────────────────────────────────────────

@pytest.fixture
def raw_video_item_payload():
    return {
        "id": "dQw4w9WgXcQ",
        "snippet": {
            "title": "Test Video",
            "description": "A description",
            "publishedAt": "2024-01-15T10:00:00Z",
            "thumbnails": {
                "default": {"url": "https://img.youtube.com/vi/dQw4w9WgXcQ/default.jpg"},
                "high": {"url": "https://img.youtube.com/vi/dQw4w9WgXcQ/hqdefault.jpg", "width": 480, "height": 360},
            },
            "liveBroadcastContent": "none",
        },
        "statistics": {
            "viewCount": "1000000",
            "likeCount": "50000",
            "commentCount": "3000",
        },
    }


@pytest.fixture
def raw_comment_thread_payload():
    return {
        "id": "thread_abc123",
        "snippet": {
            "videoId": "dQw4w9WgXcQ",
            "topLevelComment": {
                "id": "comment_abc123",
                "snippet": {
                    "textOriginal": "Great video!",
                    "textDisplay": "Great video!",
                    "authorDisplayName": "User One",
                    "authorChannelId": {"value": "UCxxxxxx"},
                    "likeCount": 5,
                    "publishedAt": "2024-01-16T08:00:00Z",
                    "updatedAt": "2024-01-16T08:00:00Z",
                },
            },
            "totalReplyCount": 2,
            "canReply": True,
        },
    }
