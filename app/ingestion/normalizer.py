# app/ingestion/normalizer.py
"""
Transforms raw YouTube Data API v3 payloads into normalised Post and Comment
domain models.  No I/O — pure data transformation.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from uuid import UUID

from app.models.ingestion_models import Comment, Post, RawCommentThreadItem, RawVideoItem

logger = logging.getLogger(__name__)

# Regex to strip HTML tags from YouTube comment textDisplay
_HTML_TAG_RE = re.compile(r"<[^>]+>")
# Collapse runs of whitespace
_WHITESPACE_RE = re.compile(r"\s+")


def _parse_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        # YouTube returns ISO 8601 with Z suffix
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _safe_int(value: str | int | None) -> int:
    try:
        return int(value or 0)
    except (ValueError, TypeError):
        return 0


def _clean_text(raw: str | None) -> str | None:
    """Strip HTML tags and normalise whitespace from a comment body."""
    if not raw:
        return None
    cleaned = _HTML_TAG_RE.sub(" ", raw)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned or None


def _best_thumbnail(thumbnails: dict | None) -> str | None:
    if not thumbnails:
        return None
    for key in ("maxres", "standard", "high", "medium", "default"):
        t = thumbnails.get(key)
        if t and t.get("url"):
            return t["url"]
    return None


def _infer_post_type(snippet: dict | None) -> str:
    """
    Infer video type from snippet metadata.
    YouTube Shorts are ≤60-second vertical videos — we can't detect them
    from the API alone without duration (part='contentDetails'), so we tag
    live broadcasts and fall back to 'video' for the rest.
    """
    if not snippet:
        return "video"
    live = snippet.get("liveBroadcastContent", "none")
    if live == "live":
        return "live"
    if live == "upcoming":
        return "live"
    return "video"


# ── Post normalisation ────────────────────────────────────────────────────────

def normalize_video_item(item: dict, source_id: UUID) -> Post | None:
    """
    Normalise a videos.list item (with snippet + statistics) into a Post.
    Returns None if the item is missing an id or snippet.
    """
    video_id = item.get("id")
    if not video_id:
        logger.warning("[Normalizer] Skipping video item with no id")
        return None

    snippet = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    thumbnails = snippet.get("thumbnails") or {}

    return Post(
        source_id=source_id,
        platform="youtube",
        platform_post_id=video_id,
        post_type=_infer_post_type(snippet),
        title=snippet.get("title"),
        description=snippet.get("description"),
        thumbnail_url=_best_thumbnail(thumbnails),
        published_at=_parse_dt(snippet.get("publishedAt")),
        view_count=_safe_int(stats.get("viewCount")),
        like_count=_safe_int(stats.get("likeCount")),
        comment_count=_safe_int(stats.get("commentCount")),
    )


def normalize_search_item(item: dict, source_id: UUID) -> Post | None:
    """
    Normalise a search.list item into a Post (no statistics — requires a
    follow-up videos.list call to enrich).
    """
    id_block = item.get("id") or {}
    video_id = id_block.get("videoId") if isinstance(id_block, dict) else None
    if not video_id:
        return None

    snippet = item.get("snippet") or {}
    thumbnails = snippet.get("thumbnails") or {}

    return Post(
        source_id=source_id,
        platform="youtube",
        platform_post_id=video_id,
        post_type=_infer_post_type(snippet),
        title=snippet.get("title"),
        description=snippet.get("description"),
        thumbnail_url=_best_thumbnail(thumbnails),
        published_at=_parse_dt(snippet.get("publishedAt")),
    )


# ── Comment normalisation ─────────────────────────────────────────────────────

def normalize_comment_thread(item: dict, job_id: UUID) -> list[Comment]:
    """
    Normalise a commentThreads.list item into a list of Comment objects.
    The first item is the top-level comment; subsequent items are replies
    (if the thread includes them).
    """
    comments: list[Comment] = []

    thread_id = item.get("id", "")
    thread_snippet = item.get("snippet") or {}
    top_level_raw = thread_snippet.get("topLevelComment") or {}
    reply_count = _safe_int(thread_snippet.get("totalReplyCount", 0))

    top_snippet = top_level_raw.get("snippet") or {}
    top_comment_id = top_level_raw.get("id") or thread_id

    text_original = top_snippet.get("textOriginal") or top_snippet.get("textDisplay") or ""
    if not text_original.strip():
        return comments  # Skip empty comments

    author_channel_raw = top_snippet.get("authorChannelId") or {}
    author_channel_id = (
        author_channel_raw.get("value")
        if isinstance(author_channel_raw, dict)
        else None
    )

    comments.append(
        Comment(
            job_id=job_id,
            youtube_comment_id=top_comment_id,
            author_name=top_snippet.get("authorDisplayName"),
            author_channel_id=author_channel_id,
            text_original=text_original,
            text_cleaned=_clean_text(top_snippet.get("textDisplay")),
            like_count=_safe_int(top_snippet.get("likeCount", 0)),
            reply_count=reply_count,
            is_reply=False,
            parent_comment_id=None,
            published_at=_parse_dt(top_snippet.get("publishedAt")),
        )
    )

    # Include replies if the API returned them inline
    replies_block = item.get("replies") or {}
    for reply_raw in replies_block.get("comments", []):
        reply_snippet = reply_raw.get("snippet") or {}
        reply_text = reply_snippet.get("textOriginal") or reply_snippet.get("textDisplay") or ""
        if not reply_text.strip():
            continue

        reply_author_raw = reply_snippet.get("authorChannelId") or {}
        reply_author_id = (
            reply_author_raw.get("value") if isinstance(reply_author_raw, dict) else None
        )

        comments.append(
            Comment(
                job_id=job_id,
                youtube_comment_id=reply_raw.get("id", ""),
                author_name=reply_snippet.get("authorDisplayName"),
                author_channel_id=reply_author_id,
                text_original=reply_text,
                text_cleaned=_clean_text(reply_snippet.get("textDisplay")),
                like_count=_safe_int(reply_snippet.get("likeCount", 0)),
                reply_count=0,
                is_reply=True,
                parent_comment_id=top_comment_id,
                published_at=_parse_dt(reply_snippet.get("publishedAt")),
            )
        )

    return comments