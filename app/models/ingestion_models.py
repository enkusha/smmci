# app/models/ingestion_models.py
"""
Normalised domain models for ingested YouTube data.
Raw API payloads → these models → database rows.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


# ── Raw YouTube API payloads (as returned by the Data API v3) ─────────────────

class RawYouTubeThumbnail(BaseModel):
    url: str
    width: int | None = None
    height: int | None = None


class RawYouTubeThumbnails(BaseModel):
    default: RawYouTubeThumbnail | None = None
    medium: RawYouTubeThumbnail | None = None
    high: RawYouTubeThumbnail | None = None
    standard: RawYouTubeThumbnail | None = None
    maxres: RawYouTubeThumbnail | None = None


class RawVideoSnippet(BaseModel):
    title: str | None = None
    description: str | None = None
    publishedAt: str | None = None   # ISO 8601
    thumbnails: RawYouTubeThumbnails | None = None
    liveBroadcastContent: str | None = None  # 'none' | 'live' | 'upcoming'


class RawVideoStatistics(BaseModel):
    viewCount: str | None = None
    likeCount: str | None = None
    commentCount: str | None = None


class RawVideoItem(BaseModel):
    id: str
    snippet: RawVideoSnippet | None = None
    statistics: RawVideoStatistics | None = None


class RawSearchItem(BaseModel):
    """Item returned by search.list (has id.videoId, not top-level id)."""
    id: dict | None = None        # {"kind": "youtube#video", "videoId": "..."}
    snippet: RawVideoSnippet | None = None


class RawCommentSnippet(BaseModel):
    textOriginal: str | None = None
    textDisplay: str | None = None
    authorDisplayName: str | None = None
    authorChannelId: dict | None = None   # {"value": "UC..."}
    likeCount: int | None = None
    publishedAt: str | None = None
    updatedAt: str | None = None


class RawCommentThreadSnippet(BaseModel):
    videoId: str | None = None
    topLevelComment: dict | None = None
    totalReplyCount: int | None = None
    canReply: bool | None = None


class RawCommentThreadItem(BaseModel):
    id: str                               # comment thread ID
    snippet: RawCommentThreadSnippet | None = None
    replies: dict | None = None           # {"comments": [...]}


# ── Normalised domain models ──────────────────────────────────────────────────

class Post(BaseModel):
    """Normalised YouTube video ready to be written to the posts table."""
    source_id: UUID
    platform: str = "youtube"
    platform_post_id: str
    post_type: str = "video"           # 'video' | 'short' | 'live'
    title: str | None = None
    description: str | None = None
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    view_count: int = 0
    like_count: int = 0
    comment_count: int = 0


class Comment(BaseModel):
    """Normalised YouTube comment ready to be written to youtube_comments."""
    job_id: UUID
    youtube_comment_id: str
    author_name: str | None = None
    author_channel_id: str | None = None
    text_original: str
    text_cleaned: str | None = None
    like_count: int = 0
    reply_count: int = 0
    is_reply: bool = False
    parent_comment_id: str | None = None
    published_at: datetime | None = None
    # Text Processing Pipeline additional fields
    detected_language: str | None = None
    is_spam: bool = False
    spam_score: float = 0.0
    sentiment_label: str | None = None
    sentiment_score: float | None = None
    sentiment_confidence: float | None = None
    aspect_scores: list[dict] | None = None
    topics: list[str] | None = None


# ── Ingestion config passed to each pipeline run ──────────────────────────────

class VideoIngestionConfig(BaseModel):
    source_id: UUID
    channel_id: str
    max_videos: int = 5
    max_videos_total: int | None = None  # Cap total videos to ingest (latest + popular)
    fetch_stats: bool = True


class CommentIngestionConfig(BaseModel):
    source_id: UUID
    job_id: UUID
    video_id: str
    post_id: UUID | None = None
    max_comments: int = 50
    language_filter: str | None = None   # BCP-47 e.g. 'en'


# ── Ingestion results ─────────────────────────────────────────────────────────

class IngestionResult(BaseModel):
    success: bool
    items_fetched: int = 0
    items_saved: int = 0
    api_calls_made: int = 0
    quota_units_used: int = 0
    error_code: str | None = None
    error_message: str | None = None
    partial: bool = False              # True if stopped early (rate limit / max reached)