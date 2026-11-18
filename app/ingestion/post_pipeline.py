# app/ingestion/post_pipeline.py
"""
Post ingestion pipeline.

Flow:
  1. Load resume cursor (so we can continue from where we left off)
  2. Call search.list page by page to get video IDs
  3. Batch-enrich with videos.list (stats + full snippet, 1 quota unit per batch)
  4. Normalise each item into a Post model
  5. Upsert into posts table
  6. Save cursor after each page (crash-safe)
  7. Clear cursor on clean completion

Ingestion is source-centric: each run is scoped to a source (which belongs to a workspace).
"""
from __future__ import annotations

import logging
from uuid import UUID

from app.ingestion.ingestion_repository import (
    bulk_insert_comments,
    clear_cursor,
    create_job_log,
    finish_job_log,
    get_cursor,
    save_cursor,
    upsert_posts,
)
from app.ingestion.normalizer import normalize_search_item, normalize_video_item
from app.ingestion.youtube_client import (
    CommentsDisabledError,
    QuotaExceededError,
    RateLimitError,
    YouTubeAPIError,
    YouTubeClient,
)
from app.models.ingestion_models import IngestionResult, VideoIngestionConfig

logger = logging.getLogger(__name__)

CURSOR_TYPE = "channel_videos"


async def run_post_ingestion(
    config: VideoIngestionConfig,
    user_id: UUID,
) -> IngestionResult:
    """
    Ingest all (up to max_videos) videos from a YouTube channel.
    Saves results to the posts table. Resumable on failure via cursor.
    
    Uses source_id to scope ingestion - the source contains workspace context
    and the resolved channel_id.

    If max_videos_total is set, fetches latest + popular videos (combined and deduplicated).
    """
    log_id = await create_job_log(
        source_id=config.source_id,
        job_type=CURSOR_TYPE,
        target_id=config.channel_id,
    )

    client = YouTubeClient(
        source_id=config.source_id,
        user_id=user_id,
    )

    result = IngestionResult(success=False)

    try:
        # Resume from saved cursor if one exists
        page_token, already_fetched = await get_cursor(
            config.source_id, CURSOR_TYPE, config.channel_id
        )
        if page_token:
            logger.info(
                "[PostPipeline] Resuming from cursor, already_fetched=%d", already_fetched
            )

        total_fetched = already_fetched
        total_saved = 0

        # If max_videos_total is set, fetch from both date and viewCount orders
        if config.max_videos_total:
            all_video_ids: dict[str, dict] = {}  # videoId -> {order, snippet}
            orders = ["date", "viewCount"]

            for order in orders:
                order_page_token = None
                order_fetched = 0

                while order_fetched < config.max_videos:
                    remaining = config.max_videos - order_fetched
                    page_size = min(remaining, 5)

                    search_items, next_page_token = await client.get_channel_videos(
                        channel_id=config.channel_id,
                        max_results=page_size,
                        page_token=order_page_token,
                        order=order,
                    )

                    if not search_items:
                        break

                    for item in search_items:
                        vid = item.get("id", {}).get("videoId")
                        if vid and vid not in all_video_ids:
                            all_video_ids[vid] = {"order": order, "item": item}

                    order_fetched += len(search_items)
                    order_page_token = next_page_token
                    if not next_page_token:
                        break

            # Take top max_videos_total from combined results (prioritize date for latest)
            sorted_ids = sorted(
                all_video_ids.keys(),
                key=lambda vid: (
                    0 if all_video_ids[vid]["order"] == "date" else 1,
                    vid,  # deterministic tie-break
                ),
            )
            selected_ids = sorted_ids[: config.max_videos_total]
            selected_items = [all_video_ids[vid]["item"] for vid in selected_ids]

            # Enrich with videos.list for stats
            enriched_items: list[dict] = []
            if selected_items and config.fetch_stats:
                video_ids = [item.get("id", {}).get("videoId") for item in selected_items]
                enriched_items = await client.get_video_details(video_ids)
            else:
                enriched_items = selected_items

            # Normalise
            posts = []
            for item in enriched_items:
                is_video_item = "statistics" in item or (
                    isinstance(item.get("id"), str)
                )
                if is_video_item:
                    post = normalize_video_item(item, config.source_id)
                else:
                    post = normalize_search_item(item, config.source_id)

                if post:
                    posts.append(post)

            # Persist
            saved = await upsert_posts(posts)
            total_fetched = len(selected_items)
            total_saved = saved

            # Save cursor to mark completion
            await save_cursor(
                config.source_id,
                CURSOR_TYPE,
                config.channel_id,
                None,  # No more pages
                total_fetched,
            )

            result = IngestionResult(
                success=True,
                items_fetched=total_fetched,
                items_saved=total_saved,
                api_calls_made=client.quota.calls,
                quota_units_used=client.quota.used,
            )
            logger.info(
                "[PostPipeline] Completed channel=%s fetched=%d saved=%d quota=%d",
                config.channel_id, total_fetched, total_saved, client.quota.used,
            )
            await clear_cursor(config.source_id, CURSOR_TYPE, config.channel_id)
            return result

        # Original flow: single order (date) with max_videos per run
        while total_fetched < config.max_videos:
            remaining = config.max_videos - total_fetched
            page_size = min(remaining, 5)

            # Step 1 — fetch a page of video IDs via search.list (100 quota units)
            search_items, next_page_token = await client.get_channel_videos(
                channel_id=config.channel_id,
                max_results=page_size,
                page_token=page_token,
            )

            if not search_items:
                break

            # Step 2 — enrich with videos.list for stats (1 quota unit per 50)
            video_ids = [
                item.get("id", {}).get("videoId")
                for item in search_items
                if isinstance(item.get("id"), dict) and item["id"].get("videoId")
            ]

            enriched_items: list[dict] = []
            if video_ids and config.fetch_stats:
                enriched_items = await client.get_video_details(video_ids)
            else:
                enriched_items = search_items   # fall back to search snippets (no stats)

            # Step 3 — normalise
            posts = []
            for item in enriched_items:
                # Determine whether this came from videos.list or search.list
                is_video_item = "statistics" in item or (
                    isinstance(item.get("id"), str)
                )
                if is_video_item:
                    post = normalize_video_item(item, config.source_id)
                else:
                    post = normalize_search_item(item, config.source_id)

                if post:
                    posts.append(post)

            # Step 4 — persist
            saved = await upsert_posts(posts)
            total_fetched += len(search_items)
            total_saved += saved

            logger.info(
                "[PostPipeline] channel=%s page done: fetched=%d saved=%d quota_used=%d",
                config.channel_id, total_fetched, total_saved, client.quota.used,
            )

            # Save cursor after every page — crash-safe
            await save_cursor(
                config.source_id,
                CURSOR_TYPE,
                config.channel_id,
                next_page_token,
                total_fetched,
            )

            page_token = next_page_token
            if not next_page_token:
                break   # No more pages

        # All pages processed — clear the cursor
        await clear_cursor(config.source_id, CURSOR_TYPE, config.channel_id)

        result = IngestionResult(
            success=True,
            items_fetched=total_fetched,
            items_saved=total_saved,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
        )
        logger.info(
            "[PostPipeline] Completed channel=%s fetched=%d saved=%d quota=%d",
            config.channel_id, total_fetched, total_saved, client.quota.used,
        )

    except QuotaExceededError as exc:
        logger.error("[PostPipeline] Quota exceeded: %s", exc)
        result = IngestionResult(
            success=False,
            items_fetched=client.quota.calls,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
            partial=True,
        )

    except RateLimitError as exc:
        logger.warning("[PostPipeline] Rate limited: %s", exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
            partial=True,
        )

    except YouTubeAPIError as exc:
        logger.error("[PostPipeline] API error: %s", exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
        )

    except Exception as exc:
        logger.exception("[PostPipeline] Unexpected error: %s", exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code="internal_error",
            error_message=str(exc),
        )

    finally:
        from app.ingestion.retry import compute_next_retry
        next_retry = None
        if not result.success:
            next_retry = compute_next_retry(
                result,
                attempt=1,
                job_type=CURSOR_TYPE,
                target_id=config.channel_id,
                source_id=str(config.source_id),
            )
        await finish_job_log(log_id, result, next_retry_at=next_retry)

    return result

SINGLE_VIDEO_JOB = "single_video"


async def run_single_video_ingestion(source_id: UUID, video_id: str) -> IngestionResult:
    """
    Ingest one specific video (a "video" source): videos.list for that ID only
    (1 quota unit), saved to posts so the normal comment pipeline picks it up.
    """
    log_id = await create_job_log(source_id=source_id, job_type=SINGLE_VIDEO_JOB, target_id=video_id)
    client = YouTubeClient(source_id=source_id, user_id=None)
    result = IngestionResult(success=False)
    try:
        items = await client.get_video_details([video_id])
        posts = [p for p in (normalize_video_item(item, source_id) for item in items) if p]
        if not posts:
            raise LookupError(f"Video {video_id} was not returned by YouTube (private or deleted?)")
        saved = await upsert_posts(posts)
        result = IngestionResult(
            success=True,
            items_fetched=len(items),
            items_saved=saved,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
        )
        logger.info("[PostPipeline] Single video %s saved=%d quota=%d", video_id, saved, client.quota.used)
    except LookupError as exc:
        logger.warning("[PostPipeline] %s", exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code="video_not_found",
            error_message=str(exc),
        )
    except YouTubeAPIError as exc:  # includes quota and rate-limit errors
        logger.error("[PostPipeline] Single video %s failed: %s", video_id, exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code=exc.code.value,
            error_message=str(exc),
        )
    except Exception as exc:
        logger.exception("[PostPipeline] Single video %s unexpected error: %s", video_id, exc)
        result = IngestionResult(
            success=False,
            api_calls_made=client.quota.calls,
            quota_units_used=client.quota.used,
            error_code="internal_error",
            error_message=str(exc),
        )
    finally:
        await finish_job_log(log_id, result, next_retry_at=None)
    return result
