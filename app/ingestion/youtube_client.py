# app/ingestion/youtube_client.py
"""
YouTube Data API v3 client.

Responsibilities:
  - Wraps every API call with retry + exponential backoff
  - Tracks quota units consumed per session
  - Raises typed exceptions so the pipeline can react appropriately
  - For sources (public channels): uses server-side API key
  - For private/user data: uses OAuth via get_valid_access_token()
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import UUID

import httpx

from app.config import settings
from app.services.token_refresh import get_valid_access_token_for_source

logger = logging.getLogger(__name__)

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

# YouTube Data API v3 quota costs per endpoint call
QUOTA_COSTS: dict[str, int] = {
    "search.list":           100,
    "videos.list":             1,
    "commentThreads.list":     1,
    "comments.list":           1,
    "channels.list":           1,
    "playlistItems.list":      1,
}

# Daily quota limit (default 10,000 units — increase via Google Cloud Console)
DAILY_QUOTA_LIMIT = 10_000

# Retry config
MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 2.0
MAX_BACKOFF_SECONDS = 64.0


class YouTubeErrorCode(str, Enum):
    QUOTA_EXCEEDED      = "quotaExceeded"
    RATE_LIMITED        = "rateLimitExceeded"
    FORBIDDEN           = "forbidden"
    NOT_FOUND           = "notFound"
    COMMENTS_DISABLED   = "commentsDisabled"
    VIDEO_NOT_FOUND     = "videoNotFound"
    UNAUTHORIZED        = "authError"
    UNKNOWN             = "unknown"


class YouTubeAPIError(Exception):
    def __init__(self, code: YouTubeErrorCode, message: str, status_code: int = 0):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class QuotaExceededError(YouTubeAPIError):
    """Raised when the daily quota is exhausted — stop all ingestion for this account."""
    pass


class RateLimitError(YouTubeAPIError):
    """Raised on per-minute rate limiting — back off and retry."""
    pass


class CommentsDisabledError(YouTubeAPIError):
    """Raised when a video has comments disabled — skip gracefully."""
    pass


@dataclass
class QuotaTracker:
    """Tracks API quota consumed in a single ingestion session."""
    used: int = 0
    calls: int = 0
    _session_start: float = field(default_factory=time.monotonic)

    def charge(self, endpoint: str) -> None:
        cost = QUOTA_COSTS.get(endpoint, 1)
        self.used += cost
        self.calls += 1
        logger.debug("[Quota] %s cost=%d total_used=%d", endpoint, cost, self.used)

    def remaining(self) -> int:
        return max(0, DAILY_QUOTA_LIMIT - self.used)

    def elapsed_seconds(self) -> float:
        return time.monotonic() - self._session_start


def _parse_error(response_json: dict) -> YouTubeAPIError:
    """Extract a typed error from a YouTube API error response body."""
    try:
        errors = response_json["error"]["errors"]
        reason = errors[0].get("reason", "") if errors else ""
        message = response_json["error"].get("message", "Unknown error")
        code = response_json["error"].get("code", 0)
    except (KeyError, IndexError):
        reason = ""
        message = str(response_json)
        code = 0

    if reason in ("quotaExceeded", "dailyLimitExceeded"):
        return QuotaExceededError(YouTubeErrorCode.QUOTA_EXCEEDED, message, code)
    if reason in ("rateLimitExceeded", "userRateLimitExceeded"):
        return RateLimitError(YouTubeErrorCode.RATE_LIMITED, message, code)
    if reason in ("commentsDisabled", "videoNotFound"):
        return CommentsDisabledError(YouTubeErrorCode.COMMENTS_DISABLED, message, code)
    if code == 401:
        return YouTubeAPIError(YouTubeErrorCode.UNAUTHORIZED, message, code)
    if code == 403:
        return YouTubeAPIError(YouTubeErrorCode.FORBIDDEN, message, code)
    if code == 404:
        return YouTubeAPIError(YouTubeErrorCode.NOT_FOUND, message, code)

    return YouTubeAPIError(YouTubeErrorCode.UNKNOWN, message, code)


async def _call_with_retry(
    *,
    source_id: UUID,
    user_id: UUID | None,
    endpoint: str,
    params: dict[str, Any],
    quota: QuotaTracker,
    use_api_key: bool = True,         # Sources use API key (public data)
    max_retries: int = MAX_RETRIES,
) -> dict:
    """
    Execute one YouTube API call with:
      - For sources (public channels): uses server API key, no OAuth needed
      - For private data: automatic OAuth token refresh before each attempt
      - Exponential backoff on rate-limit (429 / rateLimitExceeded)
      - Hard stop on quota exhaustion (quotaExceeded)
      - Typed exception on other 4xx errors
    """
    url = f"{YOUTUBE_API_BASE}/{endpoint.split('.')[0]}"
    backoff = BASE_BACKOFF_SECONDS

    for attempt in range(1, max_retries + 1):
        # Determine auth method based on use_api_key flag
        if use_api_key:
            # Public data - use server API key
            headers = {"X-Goog-Api-Key": settings.youtube_api_key}
        else:
            # Private data - need OAuth token
            if user_id is None:
                raise ValueError("user_id required for OAuth mode")
            access_token = await get_valid_access_token_for_source(source_id, user_id)
            headers = {"Authorization": f"Bearer {access_token}"}

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    url,
                    params=params,
                    headers=headers,
                )

            quota.charge(endpoint)

            if response.status_code == 200:
                return response.json()

            error_body = response.json()
            exc = _parse_error(error_body)

            # Hard stop — no point retrying if quota is exhausted
            if isinstance(exc, QuotaExceededError):
                logger.error(
                    "[YouTube] Quota exceeded for source %s after %d quota units",
                    source_id, quota.used,
                )
                raise exc

            # Rate limited — back off then retry
            if isinstance(exc, RateLimitError):
                if attempt == max_retries:
                    raise exc
                wait = min(backoff, MAX_BACKOFF_SECONDS)
                logger.warning(
                    "[YouTube] Rate limited on attempt %d/%d — backing off %.1fs",
                    attempt, max_retries, wait,
                )
                await asyncio.sleep(wait)
                backoff *= 2
                continue

            # Comments disabled / not found — let caller decide
            raise exc

        except (httpx.TimeoutException, httpx.ConnectError) as net_err:
            if attempt == max_retries:
                raise YouTubeAPIError(
                    YouTubeErrorCode.UNKNOWN,
                    f"Network error after {attempt} attempts: {net_err}",
                ) from net_err

            wait = min(backoff, MAX_BACKOFF_SECONDS)
            logger.warning(
                "[YouTube] Network error attempt %d/%d — retrying in %.1fs: %s",
                attempt, max_retries, wait, net_err,
            )
            await asyncio.sleep(wait)
            backoff *= 2

    raise YouTubeAPIError(YouTubeErrorCode.UNKNOWN, "Max retries exceeded")


class YouTubeClient:
    """
    High-level YouTube Data API v3 client.
    One instance per ingestion job — owns a QuotaTracker for that session.
    
    For sources (public channels), uses server API key.
    For private data, uses OAuth tokens.
    """

    def __init__(
        self,
        source_id: UUID,
        user_id: UUID | None = None,
        use_api_key: bool = True,
    ):
        self.source_id = source_id
        self.user_id = user_id
        self.use_api_key = use_api_key  # Sources use API key (public data)
        self.quota = QuotaTracker()

    async def get_channel_videos(
        self,
        channel_id: str,
        max_results: int = 5,
        page_token: str | None = None,
        order: str = "date",
    ) -> tuple[list[dict], str | None]:
        """
        Fetch a page of videos for a channel using search.list.
        Returns (items, next_page_token).
        Costs 100 quota units per call — use sparingly.
        
        order: "date" (latest) or "viewCount" (most popular)
        """
        params: dict[str, Any] = {
            "part": "snippet",
            "channelId": channel_id,
            "type": "video",
            "order": order,
            "maxResults": min(max_results, 50),
        }
        if page_token:
            params["pageToken"] = page_token

        data = await _call_with_retry(
            source_id=self.source_id,
            user_id=self.user_id,
            endpoint="search.list",
            params=params,
            quota=self.quota,
            use_api_key=self.use_api_key,
        )
        return data.get("items", []), data.get("nextPageToken")

    async def get_video_details(self, video_ids: list[str]) -> list[dict]:
        """
        Fetch full snippet + statistics for up to 50 videos in one call.
        Costs 1 quota unit per call.
        """
        # Batch in groups of 5 (API limit)
        results: list[dict] = []
        for i in range(0, len(video_ids), 5):
            batch = video_ids[i : i + 5]
            data = await _call_with_retry(
                source_id=self.source_id,
                user_id=self.user_id,
                endpoint="videos.list",
                params={
                    "part": "snippet,statistics",
                    "id": ",".join(batch),
                },
                quota=self.quota,
                use_api_key=self.use_api_key,
            )
            results.extend(data.get("items", []))
        return results

    async def get_comment_threads(
        self,
        video_id: str,
        max_results: int = 100,
        page_token: str | None = None,
        language: str | None = None,
    ) -> tuple[list[dict], str | None]:
        """
        Fetch a page of top-level comment threads for a video.
        Returns (items, next_page_token).
        Costs 1 quota unit per call.
        """
        params: dict[str, Any] = {
            "part": "snippet,replies",
            "videoId": video_id,
            "maxResults": min(max_results, 100),
            "order": "relevance",
            "textFormat": "plainText",
        }
        if page_token:
            params["pageToken"] = page_token
        if language:
            params["relevanceLanguage"] = language

        data = await _call_with_retry(
            source_id=self.source_id,
            user_id=self.user_id,
            endpoint="commentThreads.list",
            params=params,
            quota=self.quota,
            use_api_key=self.use_api_key,
        )
        return data.get("items", []), data.get("nextPageToken")

    async def get_channel_info(self, channel_id: str) -> dict | None:
        """Fetch channel snippet + statistics. Costs 1 quota unit."""
        data = await _call_with_retry(
            source_id=self.source_id,
            user_id=self.user_id,
            endpoint="channels.list",
            params={
                "part": "snippet,statistics",
                "id": channel_id,
            },
            quota=self.quota,
            use_api_key=self.use_api_key,
        )
        items = data.get("items", [])
        return items[0] if items else None