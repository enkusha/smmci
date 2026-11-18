# app/routes/ingestion.py
"""
HTTP endpoints to manually trigger ingestion jobs.
Useful for: first-run setup, admin tooling, testing.
The scheduler handles automated periodic runs.
"""
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import BaseModel

from app.ingestion.comment_pipeline import run_comment_ingestion
from app.ingestion.post_pipeline import run_post_ingestion
from app.middleware.auth import CurrentUser
from app.models.ingestion_models import (
    CommentIngestionConfig,
    IngestionResult,
    VideoIngestionConfig,
)
from app.services.social_account_repository import get_social_account_with_tokens

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ingestion", tags=["Ingestion"])


class TriggerPostIngestionRequest(BaseModel):
    source_id: UUID
    max_videos: int = 5
    max_videos_total: int | None = None


class TriggerCommentIngestionRequest(BaseModel):
    source_id: UUID
    job_id: UUID
    video_id: str
    max_comments: int = 5
    language_filter: str | None = None


class IngestionTriggerResponse(BaseModel):
    success: bool
    message: str
    result: IngestionResult | None = None


# ─────────────────────────────────────────────────────────────────────────────
# POST /ingestion/posts
# Trigger post (video) ingestion for a connected account
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/posts",
    response_model=IngestionTriggerResponse,
    summary="Trigger video ingestion for a YouTube account",
)
async def trigger_post_ingestion(
    body: TriggerPostIngestionRequest,
    user_id: UUID = CurrentUser,
) -> IngestionTriggerResponse:
    account = await get_social_account_with_tokens(body.source_id, user_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Social account not found or not connected.",
        )

    channel_id = account.platform_user_id
    if not channel_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Account has no associated channel ID.",
        )

    config = VideoIngestionConfig(
        source_id=body.source_id,
        channel_id=channel_id,
        max_videos=body.max_videos,
        max_videos_total=body.max_videos_total,
        fetch_stats=True,
    )

    logger.info(
        "[Ingestion] Manual post ingestion triggered: account=%s channel=%s",
        body.source_id, channel_id,
    )

    result = await run_post_ingestion(config, user_id=user_id)

    return IngestionTriggerResponse(
        success=result.success,
        message=(
            f"Ingested {result.items_fetched} videos "
            f"({result.items_saved} new/updated) using {result.quota_units_used} quota units."
            if result.success
            else f"Ingestion failed: {result.error_message}"
        ),
        result=result,
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /ingestion/comments
# Trigger comment ingestion for a specific video
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/comments",
    response_model=IngestionTriggerResponse,
    summary="Trigger comment ingestion for a specific video",
)
async def trigger_comment_ingestion(
    body: TriggerCommentIngestionRequest,
    user_id: UUID = CurrentUser,
) -> IngestionTriggerResponse:
    account = await get_social_account_with_tokens(body.source_id, user_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Social account not found or not connected.",
        )

    config = CommentIngestionConfig(
        source_id=body.source_id,
        job_id=body.job_id,
        video_id=body.video_id,
        max_comments=body.max_comments,
        language_filter=body.language_filter,
    )

    logger.info(
        "[Ingestion] Manual comment ingestion triggered: account=%s video=%s",
        body.source_id, body.video_id,
    )

    result = await run_comment_ingestion(config, user_id=user_id)

    return IngestionTriggerResponse(
        success=result.success,
        message=(
            f"Ingested {result.items_fetched} comment threads "
            f"({result.items_saved} saved) using {result.quota_units_used} quota units."
            if result.success
            else f"Ingestion failed: {result.error_message}"
        ),
        result=result,
    )


# ─────────────────────────────────────────────────────────────────────────────
# POST /ingestion/analyze
# Trigger multimodal analysis (NLP + vision) on ingested comments and thumbnails
# ─────────────────────────────────────────────────────────────────────────────
class TriggerAnalysisRequest(BaseModel):
    job_id: UUID
    source_id: UUID


class AnalysisTriggerResponse(BaseModel):
    success: bool
    message: str


@router.post(
    "/analyze",
    response_model=AnalysisTriggerResponse,
    summary="Trigger multimodal analysis on ingested content",
)
async def trigger_analysis(
    body: TriggerAnalysisRequest,
    background_tasks: BackgroundTasks,
    user_id: UUID = CurrentUser,
) -> AnalysisTriggerResponse:
    """
    Manually trigger multimodal analysis (NLP sentiment + vision pipeline)
    on all pending comments and thumbnails for a job.
    Typically run automatically by the scheduler after ingestion.
    """
    from app.ingestion.multimodal_analysis_pipeline import run_multimodal_analysis

    logger.info(
        "[Ingestion] Manual multimodal analysis triggered: job=%s source=%s",
        body.job_id, body.source_id,
    )
    background_tasks.add_task(run_multimodal_analysis, body.job_id, body.source_id)

    return AnalysisTriggerResponse(
        success=True,
        message="Multimodal analysis queued — will run in the background.",
    )