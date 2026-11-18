# app/services/source_resolver.py
"""
Resolves a user-pasted YouTube channel URL to a canonical channel ID.

Supported URL formats:
  https://www.youtube.com/channel/UCxxxxxx
  https://www.youtube.com/c/ChannelHandle
  https://www.youtube.com/@Handle
  https://www.youtube.com/user/LegacyUsername

Uses a server-side YouTube API key (no OAuth required for public data).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

# Patterns to extract the identifier from a URL
_CHANNEL_ID_RE  = re.compile(r"youtube\.com/channel/(UC[\w-]{22})")
_HANDLE_RE      = re.compile(r"youtube\.com/@([\w.-]+)")
_CUSTOM_RE      = re.compile(r"youtube\.com/c/([\w.-]+)")
_USER_RE        = re.compile(r"youtube\.com/user/([\w.-]+)")


@dataclass
class ResolvedChannel:
    channel_id: str
    channel_name: str | None
    thumbnail_url: str | None


class ChannelResolutionError(Exception):
    pass


def _extract_identifiers(url: str) -> tuple[str | None, str | None]:
    """
    Returns (channel_id_or_None, handle_or_name_or_None).
    channel_id is returned directly when the URL contains /channel/UC...
    handle/name is returned for @handle, /c/, and /user/ URLs.
    """
    # Direct channel ID — no API call needed to resolve
    m = _CHANNEL_ID_RE.search(url)
    if m:
        return m.group(1), None

    # @handle
    m = _HANDLE_RE.search(url)
    if m:
        return None, "@" + m.group(1)

    # /c/CustomName
    m = _CUSTOM_RE.search(url)
    if m:
        return None, m.group(1)

    # /user/LegacyName
    m = _USER_RE.search(url)
    if m:
        return None, m.group(1)

    return None, None


async def _lookup_channel_by_id(channel_id: str) -> ResolvedChannel | None:
    """Fetch channel details when we already know the channel ID."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{YOUTUBE_API_BASE}/channels",
            params={
                "part": "snippet",
                "id": channel_id,
                "key": settings.youtube_api_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    items = data.get("items", [])
    if not items:
        return None

    snippet = items[0].get("snippet", {})
    thumbnails = snippet.get("thumbnails", {})
    thumb = (
        thumbnails.get("medium", {}).get("url")
        or thumbnails.get("default", {}).get("url")
    )
    return ResolvedChannel(
        channel_id=items[0]["id"],
        channel_name=snippet.get("title"),
        thumbnail_url=thumb,
    )


async def _lookup_channel_by_handle(handle: str) -> ResolvedChannel | None:
    """
    Resolve @handle or custom URL using the forHandle / forUsername param.
    YouTube API v3 supports forHandle for @-style handles.
    """
    async with httpx.AsyncClient(timeout=15.0) as client:
        # Try forHandle first (works for @handle)
        param_key = "forHandle" if handle.startswith("@") else "forUsername"
        resp = await client.get(
            f"{YOUTUBE_API_BASE}/channels",
            params={
                "part": "snippet",
                param_key: handle,
                "key": settings.youtube_api_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    items = data.get("items", [])

    # Fall back to search.list if direct lookup fails (handles /c/ URLs)
    if not items and not handle.startswith("@"):
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{YOUTUBE_API_BASE}/search",
                params={
                    "part": "snippet",
                    "type": "channel",
                    "q": handle,
                    "maxResults": 1,
                    "key": settings.youtube_api_key,
                },
            )
            resp.raise_for_status()
            search_data = resp.json()

        search_items = search_data.get("items", [])
        if not search_items:
            return None

        channel_id = search_items[0].get("id", {}).get("channelId")
        if not channel_id:
            return None

        return await _lookup_channel_by_id(channel_id)

    if not items:
        return None

    snippet = items[0].get("snippet", {})
    thumbnails = snippet.get("thumbnails", {})
    thumb = (
        thumbnails.get("medium", {}).get("url")
        or thumbnails.get("default", {}).get("url")
    )
    return ResolvedChannel(
        channel_id=items[0]["id"],
        channel_name=snippet.get("title"),
        thumbnail_url=thumb,
    )


async def resolve_channel_url(url: str) -> ResolvedChannel:
    """
    Main entry point: resolve any YouTube channel URL into a ResolvedChannel.

    Raises:
        ChannelResolutionError: if the URL is not a recognisable YouTube channel
                                URL, or the channel cannot be found.
    """
    url = url.strip()
    if not url:
        raise ChannelResolutionError("Channel URL cannot be empty.")

    # Normalise: strip trailing slash, www., etc.
    url = re.sub(r"^https?://", "", url).strip("/")
    if not url.startswith(("youtube.com", "www.youtube.com")):
        raise ChannelResolutionError(
            "Only YouTube channel URLs are supported at this time. "
            "(This build currently supports public YouTube channel sources.)"
        )
    url = "https://" + url

    channel_id, handle = _extract_identifiers(url)

    try:
        if channel_id:
            resolved = await _lookup_channel_by_id(channel_id)
        elif handle:
            resolved = await _lookup_channel_by_handle(handle)
        else:
            raise ChannelResolutionError(
                f"Could not parse a channel identifier from: {url}"
            )
    except httpx.HTTPStatusError as exc:
        raise ChannelResolutionError(
            f"YouTube API error while resolving channel: {exc.response.status_code}"
        ) from exc
    except httpx.RequestError as exc:
        raise ChannelResolutionError(
            f"Network error while resolving channel: {exc}"
        ) from exc

    if resolved is None:
        raise ChannelResolutionError(
            f"No YouTube channel found for URL: {url}"
        )

    logger.info(
        "[SourceResolver] Resolved %s → channel_id=%s name=%s",
        url, resolved.channel_id, resolved.channel_name,
    )
    return resolved


# ── Single-video sources ──────────────────────────────────────────────────────

_VIDEO_ID = r"([\w-]{11})"
_VIDEO_PATTERNS = [
    re.compile(r"(?:^|[/.])youtube\.com/watch\?(?:[^#]*&)?v=" + _VIDEO_ID),
    re.compile(r"(?:^|[/.])youtu\.be/" + _VIDEO_ID),
    re.compile(r"(?:^|[/.])youtube\.com/(?:shorts|live|embed|v)/" + _VIDEO_ID),
]


@dataclass
class ResolvedVideo:
    video_id: str
    title: str | None
    channel_id: str
    channel_name: str | None
    thumbnail_url: str | None


def extract_video_id(url: str) -> str | None:
    """
    Return the 11-character video ID if `url` is a YouTube video link, else None.
    Supports watch?v=, youtu.be/, /shorts/, /live/, /embed/ and m./music. hosts.
    """
    if not url:
        return None
    candidate = re.sub(r"^https?://", "", url.strip())
    candidate = re.sub(r"^(www|m|music)\.", "", candidate)
    for pattern in _VIDEO_PATTERNS:
        m = pattern.search(candidate)
        if m:
            return m.group(1)
    return None


def is_video_url(url: str) -> bool:
    return extract_video_id(url) is not None


async def resolve_video_url(url: str) -> ResolvedVideo:
    """Resolve a YouTube video link with videos.list (1 quota unit)."""
    video_id = extract_video_id(url)
    if not video_id:
        raise ChannelResolutionError(f"Could not find a YouTube video ID in: {url}")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{YOUTUBE_API_BASE}/videos",
                params={"part": "snippet,status", "id": video_id, "key": settings.youtube_api_key},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPStatusError as exc:
        raise ChannelResolutionError(
            f"YouTube API error while resolving video: {exc.response.status_code}"
        ) from exc
    except httpx.RequestError as exc:
        raise ChannelResolutionError(f"Network error while resolving video: {exc}") from exc

    items = data.get("items", [])
    if not items:
        raise ChannelResolutionError("Video not found. It may be private, deleted or age-restricted.")

    item = items[0]
    snippet = item.get("snippet", {})
    if item.get("status", {}).get("privacyStatus") == "private":
        raise ChannelResolutionError("This video is private, so its comments cannot be collected.")

    thumbnails = snippet.get("thumbnails", {})
    thumb = (
        thumbnails.get("medium", {}).get("url")
        or thumbnails.get("high", {}).get("url")
        or thumbnails.get("default", {}).get("url")
    )
    logger.info("[SourceResolver] Resolved video %s → %s (channel %s)", video_id, snippet.get("title"), snippet.get("channelId"))
    return ResolvedVideo(
        video_id=video_id,
        title=snippet.get("title"),
        channel_id=snippet.get("channelId", ""),
        channel_name=snippet.get("channelTitle"),
        thumbnail_url=thumb,
    )
