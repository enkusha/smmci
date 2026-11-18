# app/routes/workspaces.py
from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Response, status

from app.db.pool import execute, fetch, fetchrow
from app.middleware.auth import CurrentUser, get_current_user_id
from app.middleware.workspace_access import require_editor, require_owner, require_viewer
from app.models.workspace_schemas import (
    SourceProgressOut,
    AbsaSummaryOut,
    AlertOut,
    AnalysisStatusOut,
    AnalyticsOverview,
    AnalysisRunTriggerResponse,
    AnalysisWorkerRunOut,
    AnalyticsData,
    AspectAnalytics,
    AspectCreate,
    AspectOut,
    AspectSentimentExamplesOut,
    AspectSummaryOut,
    AspectUpdate,
    BrandAliasCreate,
    BrandAliasOut,
    BrandAliasUpdate,
    BrandProfileOut,
    BrandProfileUpdate,
    CommentListResponse,
    CommentOut,
    DashboardSnapshot,
    InviteMemberRequest,
    MemberOut,
    SentimentBreakdownItem,
    SourceCreate,
    SourceAnalytics,
    SourceIngestionTriggerResponse,
    SourceOut,
    SourceUpdate,
    TopicData,
    TrendDataPoint,
    WorkspaceCreate,
    WorkspaceAlertSettingsOut,
    WorkspaceAlertSettingsUpdate,
    WorkspaceOut,
    WorkspaceUpdate,
    WorkspaceWithRole,
)
from app.services.builtin_summary import MODEL_NAME as BUILTIN_SUMMARY_MODEL, build_summary, collect_source_stats
from app.services.alert_repository import (
    acknowledge_alert,
    get_alert_by_id,
    get_alerts_for_workspace,
    resolve_alert,
)
from app.services.analysis_run_repository import (
    cleanup_stale_analysis_runs,
    launch_analysis_worker_once,
    queue_analysis_run_for_workspace,
)
from app.services.analytics_repository import (
    get_analytics_weekly_trend,
    get_sentiment_breakdown,
    get_sentiment_counts,
    get_topics_for_workspace,
    get_total_mentions,
    get_unique_commenters,
    get_weekly_trend,
)
from app.services.auth_repository import get_user_by_email
from app.services.social_account_repository import get_user_social_accounts
from app.services.source_resolver import (
    ChannelResolutionError,
    extract_video_id,
    resolve_channel_url,
    resolve_video_url,
)
from app.services.workspace_repository import (
    add_member,
    count_active_alerts,
    create_aspect,
    create_brand_alias,
    create_source,
    get_video_source,
    create_workspace,
    delete_aspect,
    delete_brand_alias,
    delete_source,
    delete_workspace,
    get_absa_summary_for_source,
    get_aspect_summaries_for_workspace,
    get_aspects_for_workspace,
    get_alert_settings,
    get_brand_profile,
    get_members,
    get_source,
    get_sources_for_workspace,
    get_workspace,
    get_workspaces_for_user,
    remove_member,
    set_brand_social_account,
    update_aspect,
    update_alert_settings,
    update_brand_alias,
    update_source_error,
    update_source_limits,
    update_source_resolved,
    update_video_source_resolved,
    set_source_run_state,
    update_workspace,
    upsert_absa_summary,
)
from app.scheduler.scheduler import run_source_ingestion
from app.workers.analysis_worker import _generate_source_alerts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


def _anonymous_commenter_label(comment_id: UUID | str | None) -> str:
    """Stable public label for a commenter/comment without exposing YouTube identity."""
    raw = str(comment_id or "unknown")
    digest = sha256(raw.encode("utf-8")).hexdigest()[:6].upper()
    return f"Commenter {digest}"


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _resolve_and_activate_source(source_id: UUID, channel_url: str) -> None:
    """Background task: resolve the channel URL → real channel ID, then activate."""
    try:
        resolved = await resolve_channel_url(channel_url)
        await update_source_resolved(
            source_id=source_id,
            platform_channel_id=resolved.channel_id,
            channel_name=resolved.channel_name,
            channel_thumbnail=resolved.thumbnail_url,
        )
        logger.info("[Source] Resolved source=%s → channel=%s", source_id, resolved.channel_id)
    except ChannelResolutionError as exc:
        logger.warning("[Source] Failed to resolve source=%s: %s", source_id, exc)
        await update_source_error(source_id, str(exc))
    except Exception as exc:
        logger.exception("[Source] Unexpected error resolving source=%s: %s", source_id, exc)
        await update_source_error(source_id, "Unexpected error during validation.")


async def _resolve_and_activate_video_source(source_id: UUID, video_url: str) -> None:
    """Background task: resolve a video link, activate the source and collect its comments."""
    try:
        resolved = await resolve_video_url(video_url)
        await update_video_source_resolved(
            source_id=source_id,
            channel_id=resolved.channel_id,
            channel_name=resolved.channel_name,
            video_title=resolved.title,
            thumbnail=resolved.thumbnail_url,
        )
        logger.info("[Source] Resolved video source=%s → video=%s", source_id, resolved.video_id)
    except ChannelResolutionError as exc:
        logger.warning("[Source] Failed to resolve video source=%s: %s", source_id, exc)
        await update_source_error(source_id, str(exc))
        return
    except Exception as exc:
        logger.exception("[Source] Unexpected error resolving video source=%s: %s", source_id, exc)
        await update_source_error(source_id, "Unexpected error during validation.")
        return

    # A single video is cheap to collect (no channel listing), so start now.
    source = await get_source(source_id)
    if source:
        await run_source_ingestion(source)


async def _queue_workspace_analysis(
    workspace_id: UUID,
    background_tasks: BackgroundTasks,
    workspace_name: str | None = None,
) -> tuple[UUID, str]:
    run_id, run_status = await queue_analysis_run_for_workspace(
        workspace_id,
        workspace_name,
    )
    return run_id, run_status


async def _evaluate_workspace_alert_rules(workspace_id: UUID) -> None:
    rows = await fetch("SELECT id FROM sources WHERE workspace_id = $1", workspace_id)
    source_ids = {row["id"] for row in rows}
    if source_ids:
        await _generate_source_alerts(source_ids)


def _build_sentiment_breakdown(counts: dict) -> list[SentimentBreakdownItem]:
    """Convert sentiment counts into breakdown items with Tailwind colors."""
    total = counts.get("total", 0)
    if total == 0:
        return [
            SentimentBreakdownItem(label="Positive", value=0.0, color="from-cyan-400 to-emerald-400"),
            SentimentBreakdownItem(label="Neutral", value=0.0, color="from-gray-400 to-gray-500"),
            SentimentBreakdownItem(label="Negative", value=0.0, color="from-rose-400 to-red-500"),
        ]

    pos_pct = round((counts.get("positive", 0) / total) * 100, 1)
    neu_pct = round((counts.get("neutral", 0) / total) * 100, 1)
    neg_pct = round((counts.get("negative", 0) / total) * 100, 1)

    return [
        SentimentBreakdownItem(label="Positive", value=pos_pct, color="from-cyan-400 to-emerald-400"),
        SentimentBreakdownItem(label="Neutral", value=neu_pct, color="from-gray-400 to-gray-500"),
        SentimentBreakdownItem(label="Negative", value=neg_pct, color="from-rose-400 to-red-500"),
    ]


async def _get_analytics_overview(workspace_id: UUID, window: str, platform: str) -> AnalyticsOverview:
    interval_map = {
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
        "90d": timedelta(days=90),
    }
    args: list[object] = [workspace_id, interval_map.get(window, "7 days")]
    source_filter = ""
    if platform != "all":
        args.append(platform)
        source_filter = f" AND s.platform = ${len(args)}"

    row = await fetchrow(
        f"""
        SELECT
            COUNT(yc.id) AS total_comments,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label IN ('positive', 'neutral', 'negative')) AS analyzed_comments,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label IS NULL OR yc.aspect_analysis_completed_at IS NULL) AS pending_comments,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label = 'positive') AS positive_count,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label = 'neutral') AS neutral_count,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label = 'negative') AS negative_count,
            COALESCE(AVG(yc.sentiment_score) FILTER (WHERE yc.sentiment_score IS NOT NULL), 0) AS average_sentiment_score,
            COUNT(yc.id) FILTER (WHERE COALESCE(yc.spam_score, 0) > 0.3) AS spam_count,
            COUNT(DISTINCT yc.author_channel_id) FILTER (WHERE yc.author_channel_id IS NOT NULL) AS unique_commenters,
            COUNT(DISTINCT s.id) FILTER (WHERE s.status = 'active') AS active_sources,
            COUNT(DISTINCT s.id) AS total_sources,
            (
                SELECT COUNT(*)
                FROM alerts a
                WHERE a.workspace_id = $1
                  AND a.status != 'resolved'
            ) AS active_alerts,
            (
                SELECT COUNT(DISTINCT aspect_id)
                FROM aspect_summaries
                WHERE workspace_id = $1
            ) AS aspects_scored
        FROM sources s
        LEFT JOIN analysis_jobs aj ON aj.source_id = s.id
        LEFT JOIN youtube_comments yc ON yc.job_id = aj.id
            AND yc.created_at >= NOW() - $2::INTERVAL
        WHERE s.workspace_id = $1
          {source_filter}
        """,
        *args,
    )
    data = dict(row) if row else {}
    total = int(data.get("total_comments") or 0)
    analyzed = int(data.get("analyzed_comments") or 0)
    spam_count = int(data.get("spam_count") or 0)
    return AnalyticsOverview(
        total_comments=total,
        analyzed_comments=analyzed,
        pending_comments=int(data.get("pending_comments") or 0),
        analysis_coverage_pct=round((analyzed / total) * 100, 1) if total else 0.0,
        positive_count=int(data.get("positive_count") or 0),
        neutral_count=int(data.get("neutral_count") or 0),
        negative_count=int(data.get("negative_count") or 0),
        average_sentiment_score=round(float(data.get("average_sentiment_score") or 0), 3),
        spam_count=spam_count,
        spam_pct=round((spam_count / total) * 100, 1) if total else 0.0,
        unique_commenters=int(data.get("unique_commenters") or 0),
        active_sources=int(data.get("active_sources") or 0),
        total_sources=int(data.get("total_sources") or 0),
        active_alerts=int(data.get("active_alerts") or 0),
        aspects_scored=int(data.get("aspects_scored") or 0),
    )


async def _get_source_analytics(workspace_id: UUID, window: str, platform: str) -> list[SourceAnalytics]:
    interval_map = {
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
        "90d": timedelta(days=90),
    }
    args: list[object] = [workspace_id, interval_map.get(window, "7 days")]
    platform_filter = ""
    if platform != "all":
        args.append(platform)
        platform_filter = f" AND s.platform = ${len(args)}"
    rows = await fetch(
        f"""
        SELECT
            s.id AS source_id,
            COALESCE(s.channel_name, s.channel_url) AS channel_name,
            s.platform,
            COUNT(yc.id) AS total_comments,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label IN ('positive', 'neutral', 'negative')) AS analyzed_comments,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label = 'positive') AS positive_count,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label = 'neutral') AS neutral_count,
            COUNT(yc.id) FILTER (WHERE yc.sentiment_label = 'negative') AS negative_count,
            COALESCE(AVG(yc.sentiment_score) FILTER (WHERE yc.sentiment_score IS NOT NULL), 0) AS average_sentiment_score,
            COUNT(yc.id) FILTER (WHERE COALESCE(yc.spam_score, 0) > 0.3) AS spam_count
        FROM sources s
        LEFT JOIN analysis_jobs aj ON aj.source_id = s.id
        LEFT JOIN youtube_comments yc ON yc.job_id = aj.id
            AND yc.created_at >= NOW() - $2::INTERVAL
        WHERE s.workspace_id = $1
          {platform_filter}
        GROUP BY s.id, s.channel_name, s.channel_url, s.platform
        ORDER BY total_comments DESC, channel_name ASC
        """,
        *args,
    )
    return [
        SourceAnalytics(
            source_id=row["source_id"],
            channel_name=row["channel_name"],
            platform=row["platform"],
            total_comments=int(row["total_comments"] or 0),
            analyzed_comments=int(row["analyzed_comments"] or 0),
            positive_count=int(row["positive_count"] or 0),
            neutral_count=int(row["neutral_count"] or 0),
            negative_count=int(row["negative_count"] or 0),
            average_sentiment_score=round(float(row["average_sentiment_score"] or 0), 3),
            spam_count=int(row["spam_count"] or 0),
        )
        for row in rows
    ]


async def _get_aspect_analytics(workspace_id: UUID, platform: str) -> list[AspectAnalytics]:
    args: list[object] = [workspace_id]
    platform_filter = ""
    if platform != "all":
        args.append(platform)
        platform_filter = f" AND s.platform = ${len(args)}"
    rows = await fetch(
        f"""
        SELECT
            a.id AS aspect_id,
            a.name AS aspect_name,
            COALESCE(SUM(asm.total_mentions), 0) AS total_mentions,
            COALESCE(SUM(asm.positive_count), 0) AS positive_count,
            COALESCE(SUM(asm.neutral_count), 0) AS neutral_count,
            COALESCE(SUM(asm.negative_count), 0) AS negative_count,
            COALESCE(
                SUM(COALESCE(asm.avg_score, 0) * asm.total_mentions) /
                NULLIF(SUM(asm.total_mentions), 0),
                0
            ) AS avg_score
        FROM aspect_summaries asm
        JOIN aspects a ON a.id = asm.aspect_id
        JOIN sources s ON s.id = asm.source_id
        WHERE asm.workspace_id = $1
          {platform_filter}
        GROUP BY a.id, a.name
        HAVING COALESCE(SUM(asm.total_mentions), 0) > 0
        ORDER BY total_mentions DESC
        """,
        *args,
    )
    result = []
    for row in rows:
        total = int(row["total_mentions"] or 0)
        positive = int(row["positive_count"] or 0)
        negative = int(row["negative_count"] or 0)
        result.append(
            AspectAnalytics(
                aspect_id=row["aspect_id"],
                aspect_name=row["aspect_name"],
                total_mentions=total,
                positive_count=positive,
                neutral_count=int(row["neutral_count"] or 0),
                negative_count=negative,
                avg_score=round(float(row["avg_score"] or 0), 3),
                positive_pct=round((positive / total) * 100, 1) if total else 0.0,
                negative_pct=round((negative / total) * 100, 1) if total else 0.0,
            )
        )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Workspaces
# ─────────────────────────────────────────────────────────────────────────────

@router.get("", response_model=list[WorkspaceWithRole], summary="List my workspaces")
async def list_workspaces(user_id: UUID = CurrentUser) -> list[WorkspaceWithRole]:
    rows = await get_workspaces_for_user(user_id)
    return [WorkspaceWithRole.model_validate(r) for r in rows]


@router.post("", response_model=WorkspaceOut, status_code=201, summary="Create a workspace")
async def create_workspace_route(
    body: WorkspaceCreate,
    user_id: UUID = CurrentUser,
) -> WorkspaceOut:
    connected_accounts = await get_user_social_accounts(user_id)
    if not connected_accounts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Connect a social media account before creating a workspace.",
        )

    row = await create_workspace(user_id, body.name, body.description)
    return WorkspaceOut.model_validate(row)


@router.get("/{workspace_id}", response_model=WorkspaceOut, summary="Get a workspace")
async def get_workspace_route(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> WorkspaceOut:
    ws = await get_workspace(workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return WorkspaceOut.model_validate(ws)


@router.patch("/{workspace_id}", response_model=WorkspaceOut, summary="Update workspace name/description")
async def update_workspace_route(
    body: WorkspaceUpdate,
    workspace_id: UUID = Path(...),
    _: None = Depends(require_owner),
) -> WorkspaceOut:
    row = await update_workspace(workspace_id, body.name, body.description)
    if not row:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return WorkspaceOut.model_validate(row)


@router.delete(
    "/{workspace_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete a workspace",
)
async def delete_workspace_route(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_owner),
) -> Response:
    deleted = await delete_workspace(workspace_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─────────────────────────────────────────────────────────────────────────────
# Alert Settings
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/{workspace_id}/alert-settings",
    response_model=WorkspaceAlertSettingsOut,
    summary="Get workspace alert thresholds",
)
async def get_alert_settings_route(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> WorkspaceAlertSettingsOut:
    row = await get_alert_settings(workspace_id)
    return WorkspaceAlertSettingsOut.model_validate(row)


@router.patch(
    "/{workspace_id}/alert-settings",
    response_model=WorkspaceAlertSettingsOut,
    summary="Update workspace alert thresholds",
)
async def update_alert_settings_route(
    body: WorkspaceAlertSettingsUpdate,
    workspace_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> WorkspaceAlertSettingsOut:
    row = await update_alert_settings(
        workspace_id=workspace_id,
        negative_sentiment_pct=body.negative_sentiment_pct,
        low_average_sentiment_score=body.low_average_sentiment_score,
        spam_pct=body.spam_pct,
        min_comments=body.min_comments,
    )
    await _evaluate_workspace_alert_rules(workspace_id)
    return WorkspaceAlertSettingsOut.model_validate(row)


# ─────────────────────────────────────────────────────────────────────────────
# Brand Profile
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/{workspace_id}/brand-profile",
    response_model=BrandProfileOut,
    summary="Get workspace brand identity",
)
async def get_brand_profile_route(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> BrandProfileOut:
    row = await get_brand_profile(workspace_id)
    return BrandProfileOut.model_validate(row)


@router.patch(
    "/{workspace_id}/brand-profile",
    response_model=BrandProfileOut,
    summary="Set the connected YouTube account for this brand workspace",
)
async def update_brand_profile_route(
    body: BrandProfileUpdate,
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_editor),
) -> BrandProfileOut:
    try:
        row = await set_brand_social_account(
            workspace_id=workspace_id,
            user_id=user_id,
            account_id=body.primary_social_account_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await _queue_workspace_analysis(workspace_id, background_tasks)
    return BrandProfileOut.model_validate(row)


@router.post(
    "/{workspace_id}/brand-aliases",
    response_model=BrandAliasOut,
    status_code=201,
    summary="Add a brand alias",
)
async def add_brand_alias_route(
    body: BrandAliasCreate,
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> BrandAliasOut:
    row = await create_brand_alias(workspace_id, body.alias)
    await _queue_workspace_analysis(workspace_id, background_tasks)
    return BrandAliasOut.model_validate(row)


@router.patch(
    "/{workspace_id}/brand-aliases/{alias_id}",
    response_model=BrandAliasOut,
    summary="Update a brand alias",
)
async def update_brand_alias_route(
    body: BrandAliasUpdate,
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    alias_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> BrandAliasOut:
    row = await update_brand_alias(workspace_id, alias_id, body.alias)
    if not row:
        raise HTTPException(status_code=404, detail="Brand alias not found.")
    await _queue_workspace_analysis(workspace_id, background_tasks)
    return BrandAliasOut.model_validate(row)


@router.delete(
    "/{workspace_id}/brand-aliases/{alias_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete a brand alias",
)
async def delete_brand_alias_route(
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    alias_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> Response:
    deleted = await delete_brand_alias(workspace_id, alias_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Brand alias not found.")
    await _queue_workspace_analysis(workspace_id, background_tasks)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─────────────────────────────────────────────────────────────────────────────
# Members
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/members", response_model=list[MemberOut], summary="List workspace members")
async def list_members(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[MemberOut]:
    rows = await get_members(workspace_id)
    return [MemberOut.model_validate(r) for r in rows]


@router.post("/{workspace_id}/members", response_model=MemberOut, status_code=201, summary="Invite a member by email")
async def invite_member(
    body: InviteMemberRequest,
    workspace_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_owner),
) -> MemberOut:
    target = await get_user_by_email(body.email)
    if not target:
        raise HTTPException(status_code=404, detail=f"No user found with email {body.email}.")

    target_id = target["id"]
    if target_id == user_id and body.role != "owner":
        raise HTTPException(status_code=400, detail="You cannot change your own owner role.")

    await add_member(workspace_id, target_id, body.role, invited_by=user_id)
    members = await get_members(workspace_id)
    member = next((m for m in members if m["user_id"] == target_id), None)
    if not member:
        raise HTTPException(status_code=500, detail="Member added but could not be retrieved.")
    return MemberOut.model_validate(member)


@router.delete(
    "/{workspace_id}/members/{target_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Remove a workspace member",
)
async def remove_member_route(
    workspace_id: UUID = Path(...),
    target_user_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_owner),
) -> Response:
    if target_user_id == user_id:
        raise HTTPException(status_code=400, detail="You cannot remove yourself from your own workspace.")
    await remove_member(workspace_id, target_user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─────────────────────────────────────────────────────────────────────────────
# Sources
# ─────────────────────────────────────────────────────────────────────────────

QUEUED_STALE_AFTER = timedelta(minutes=10)
COLLECTING_STALE_AFTER = timedelta(minutes=45)


def _run_state_is_stale(source: dict) -> bool:
    """A queued/collecting state that is too old means the run died (e.g. server restart)."""
    at = source.get("run_state_at")
    if at is None:
        return True
    from datetime import datetime, timezone
    age = datetime.now(timezone.utc) - at
    if source.get("run_state") == "queued":
        return age > QUEUED_STALE_AFTER
    if source.get("run_state") == "collecting":
        return age > COLLECTING_STALE_AFTER
    return False


def _source_stage(source: dict, total: int, analysed: int, analysis_active: bool) -> tuple[str, str | None]:
    state = source.get("run_state") or "idle"
    if state in ("queued", "collecting"):
        if _run_state_is_stale(source):
            return "failed", "The run stopped unexpectedly (for example, the server restarted). Press Run now again."
        return state, None
    if state == "failed":
        return "failed", source.get("run_error")
    if total == 0:
        return "empty", source.get("run_error")
    if analysed < total:
        return ("analysing" if analysis_active else "waiting"), source.get("run_error")
    return "done", source.get("run_error")


@router.get(
    "/{workspace_id}/sources-progress",
    response_model=list[SourceProgressOut],
    summary="Live collection and analysis progress for every source",
)
async def sources_progress(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[SourceProgressOut]:
    await cleanup_stale_analysis_runs()
    active = await fetchrow(
        "SELECT EXISTS (SELECT 1 FROM analysis_worker_runs WHERE workspace_id = $1 AND status IN ('queued', 'running')) AS a",
        workspace_id,
    )
    analysis_active = bool(active["a"]) if active else False
    rows = await fetch(
        """
        SELECT s.id, s.run_state, s.run_state_at, s.run_error,
               COUNT(yc.id) AS total,
               COUNT(yc.id) FILTER (WHERE yc.aspect_analysis_completed_at IS NOT NULL) AS analysed
        FROM sources s
        LEFT JOIN analysis_jobs aj ON aj.source_id = s.id
        LEFT JOIN youtube_comments yc ON yc.job_id = aj.id
        WHERE s.workspace_id = $1
        GROUP BY s.id
        """,
        workspace_id,
    )
    out: list[SourceProgressOut] = []
    for r in rows:
        src = dict(r)
        total, analysed = int(src["total"] or 0), int(src["analysed"] or 0)
        stage, error = _source_stage(src, total, analysed, analysis_active)
        out.append(SourceProgressOut(
            source_id=src["id"],
            stage=stage,
            run_error=error,
            comments_total=total,
            comments_analysed=analysed,
            percent=None if stage in ("queued", "collecting") else (round(100 * analysed / total) if total else None),
            analysis_active=analysis_active,
            run_state_at=src["run_state_at"],
        ))
    return out


@router.get("/{workspace_id}/sources", response_model=list[SourceOut], summary="List sources in a workspace")
async def list_sources(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[SourceOut]:
    rows = await get_sources_for_workspace(workspace_id)
    return [SourceOut.model_validate(r) for r in rows]


@router.post("/{workspace_id}/sources", response_model=SourceOut, status_code=201, summary="Add a public channel URL as a source")
async def add_source(
    body: SourceCreate,
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_editor),
) -> SourceOut:
    url = body.channel_url.strip()
    video_id = extract_video_id(url) if body.platform == "youtube" else None

    if video_id:
        if await get_video_source(workspace_id, body.platform, video_id):
            raise HTTPException(status_code=409, detail="This video is already a source in this workspace.")
        row = await create_source(
            workspace_id=workspace_id,
            added_by=user_id,
            platform=body.platform,
            channel_url=url,
            ingest_interval_hours=body.ingest_interval_hours,
            max_videos_per_run=1,
            max_comments_per_video=(
                body.max_comments_per_video if "max_comments_per_video" in body.model_fields_set else 1000
            ),
            source_type="video",
            platform_video_id=video_id,
        )
        background_tasks.add_task(_resolve_and_activate_video_source, row["id"], url)
        return SourceOut.model_validate(row)

    row = await create_source(
        workspace_id=workspace_id,
        added_by=user_id,
        platform=body.platform,
        channel_url=url,
        ingest_interval_hours=body.ingest_interval_hours,
        max_videos_per_run=body.max_videos_per_run,
        max_comments_per_video=body.max_comments_per_video,
    )
    background_tasks.add_task(_resolve_and_activate_source, row["id"], url)
    return SourceOut.model_validate(row)


@router.get("/{workspace_id}/sources/{source_id}", response_model=SourceOut, summary="Get a single source")
async def get_source_route(
    workspace_id: UUID = Path(...),
    source_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> SourceOut:
    source = await get_source(source_id)
    if not source or source["workspace_id"] != workspace_id:
        raise HTTPException(status_code=404, detail="Source not found.")
    return SourceOut.model_validate(source)


@router.patch("/{workspace_id}/sources/{source_id}", response_model=SourceOut, summary="Update source ingestion limits")
async def update_source_route(
    body: SourceUpdate,
    workspace_id: UUID = Path(...),
    source_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> SourceOut:
    source = await get_source(source_id)
    if not source or source["workspace_id"] != workspace_id:
        raise HTTPException(status_code=404, detail="Source not found.")
    updated = await update_source_limits(
        source_id=source_id,
        max_videos_per_run=body.max_videos_per_run,
        max_comments_per_video=body.max_comments_per_video,
        ingest_interval_hours=body.ingest_interval_hours,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Source not found.")
    return SourceOut.model_validate(updated)


@router.post(
    "/{workspace_id}/sources/{source_id}/ingest",
    response_model=SourceIngestionTriggerResponse,
    summary="Trigger ingestion for a source now",
)
async def trigger_source_ingestion(
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    source_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> SourceIngestionTriggerResponse:
    source = await get_source(source_id)
    if not source or source["workspace_id"] != workspace_id:
        raise HTTPException(status_code=404, detail="Source not found.")

    if source["status"] != "active":
        raise HTTPException(
            status_code=409,
            detail="Source must be active before ingestion can run.",
        )

    if source.get("platform") != "youtube":
        raise HTTPException(
            status_code=422,
            detail="Manual ingestion currently supports YouTube sources only.",
        )

    if not source.get("platform_channel_id"):
        raise HTTPException(
            status_code=422,
            detail="Source has not been resolved to a channel ID yet.",
        )

    if source.get("run_state") in ("queued", "collecting") and not _run_state_is_stale(source):
        raise HTTPException(status_code=409, detail="This source is already running.")

    await set_source_run_state(source_id, "queued")
    background_tasks.add_task(run_source_ingestion, source)
    return SourceIngestionTriggerResponse(
        success=True,
        message="Source ingestion queued.",
        source_id=source_id,
    )


@router.delete(
    "/{workspace_id}/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Remove a source",
)
async def delete_source_route(
    workspace_id: UUID = Path(...),
    source_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> Response:
    source = await get_source(source_id)
    if not source or source["workspace_id"] != workspace_id:
        raise HTTPException(status_code=404, detail="Source not found.")
    await delete_source(source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ── ABSA Narrative Summary ───────────────────────────────────────────────────────

@router.post(
    "/{workspace_id}/sources/{source_id}/absa-summary",
    response_model=AbsaSummaryOut,
    summary="Generate and persist an ABSA narrative summary for a source",
)
async def generate_absa_summary(
    workspace_id: UUID = Path(...),
    source_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> AbsaSummaryOut:
    # Validate source belongs to this workspace
    source = await get_source(source_id)
    if not source or source["workspace_id"] != workspace_id:
        raise HTTPException(status_code=404, detail="Source not found.")

    # Fetch all aspect summaries for the workspace and filter to this source
    all_aspects = await get_aspect_summaries_for_workspace(workspace_id)
    filtered_aspects = [row for row in all_aspects if row["source_id"] == source_id]

    # Built-in, rule-based summary from this source's own statistics
    # (no external AI service: free, offline and reproducible).
    if source.get("source_type") == "video" and source.get("video_title"):
        source_name = f"the video \"{source['video_title']}\""
    else:
        source_name = source.get("channel_name") or source.get("channel_url", "this source")

    stats = await collect_source_stats(source_id)
    result = build_summary(source_name, stats, filtered_aspects)

    row = await upsert_absa_summary(source_id, workspace_id, result, llm_model=BUILTIN_SUMMARY_MODEL)
    return AbsaSummaryOut.model_validate(row)


@router.get(
    "/{workspace_id}/sources/{source_id}/absa-summary",
    response_model=AbsaSummaryOut,
    summary="Retrieve the stored ABSA narrative summary for a source",
)
async def get_absa_summary(
    workspace_id: UUID = Path(...),
    source_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> AbsaSummaryOut:
    row = await get_absa_summary_for_source(source_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No summary found for this source.")
    return AbsaSummaryOut.model_validate(row)


# ─────────────────────────────────────────────────────────────────────────────
# Aspects
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/aspects", response_model=list[AspectOut], summary="List aspects in a workspace")
async def list_aspects(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[AspectOut]:
    rows = await get_aspects_for_workspace(workspace_id, active_only=False)
    return [AspectOut.model_validate(r) for r in rows]


@router.post("/{workspace_id}/aspects", response_model=AspectOut, status_code=201, summary="Add an aspect for ABSA")
async def create_aspect_route(
    body: AspectCreate,
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_editor),
) -> AspectOut:
    try:
        row = await create_aspect(workspace_id, body.name, body.description, user_id)
    except Exception as exc:
        if "unique" in str(exc).lower():
            raise HTTPException(status_code=409, detail=f"Aspect '{body.name}' already exists in this workspace.")
        raise
    await _queue_workspace_analysis(workspace_id, background_tasks)
    return AspectOut.model_validate(row)


@router.patch("/{workspace_id}/aspects/{aspect_id}", response_model=AspectOut, summary="Update an aspect")
async def update_aspect_route(
    body: AspectUpdate,
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    aspect_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> AspectOut:
    row = await update_aspect(aspect_id, body.name, body.description, body.is_active)
    if not row:
        raise HTTPException(status_code=404, detail="Aspect not found.")
    if row["is_active"]:
        await _queue_workspace_analysis(workspace_id, background_tasks)
    return AspectOut.model_validate(row)


@router.delete(
    "/{workspace_id}/aspects/{aspect_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete an aspect",
)
async def delete_aspect_route(
    workspace_id: UUID = Path(...),
    aspect_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> Response:
    await delete_aspect(aspect_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─────────────────────────────────────────────────────────────────────────────
# Summaries
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/summaries", response_model=list[AspectSummaryOut], summary="Get ABSA summary per aspect per source")
async def get_summaries(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[AspectSummaryOut]:
    rows = await get_aspect_summaries_for_workspace(workspace_id)
    results = []
    for r in rows:
        total = r.get("total_mentions") or 0
        r["positive_pct"] = round(r["positive_count"] / total * 100, 1) if total else None
        r["negative_pct"] = round(r["negative_count"] / total * 100, 1) if total else None
        results.append(AspectSummaryOut.model_validate(r))
    return results


@router.get(
    "/{workspace_id}/aspect-examples",
    response_model=list[AspectSentimentExamplesOut],
    summary="Get highest-confidence positive and negative examples per aspect",
)
async def get_aspect_examples(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[AspectSentimentExamplesOut]:
    rows = await fetch(
        """
        WITH ranked AS (
            SELECT
                cas.comment_id,
                a.id AS aspect_id,
                a.name AS aspect_name,
                cas.sentiment_label AS sentiment,
                COALESCE(cas.confidence, 0) AS confidence,
                COALESCE(cas.sentiment_score, 0) AS score,
                yc.text_original AS text,
                ('Commenter ' || UPPER(SUBSTRING(MD5(yc.id::text), 1, 6))) AS author,
                COALESCE(s.channel_name, s.channel_url) AS source,
                yc.published_at AS created_at,
                ROW_NUMBER() OVER (
                    PARTITION BY a.id, cas.sentiment_label
                    ORDER BY COALESCE(cas.confidence, 0) DESC,
                             ABS(COALESCE(cas.sentiment_score, 0)) DESC,
                             yc.published_at DESC NULLS LAST
                ) AS rank
            FROM comment_aspect_scores cas
            JOIN aspects a ON a.id = cas.aspect_id
            JOIN youtube_comments yc ON yc.id = cas.comment_id
            JOIN analysis_jobs aj ON aj.id = yc.job_id
            JOIN sources s ON s.id = aj.source_id
            WHERE a.workspace_id = $1
              AND a.is_active = TRUE
              AND cas.sentiment_label IN ('positive', 'negative')
        )
        SELECT *
        FROM ranked
        WHERE rank = 1
        ORDER BY aspect_name ASC, sentiment ASC
        """,
        workspace_id,
    )

    grouped: dict[UUID, dict] = {}
    for row in rows:
        item = dict(row)
        item["author"] = _anonymous_commenter_label(item.get("comment_id"))
        aspect_id = item["aspect_id"]
        group = grouped.setdefault(
            aspect_id,
            {
                "aspect_id": aspect_id,
                "aspect_name": item["aspect_name"],
                "positive": None,
                "negative": None,
            },
        )
        sentiment = item["sentiment"]
        item.pop("rank", None)
        group[sentiment] = item

    return [AspectSentimentExamplesOut.model_validate(item) for item in grouped.values()]


# ─────────────────────────────────────────────────────────────────────────────
# Dashboard
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/dashboard", response_model=DashboardSnapshot, summary="Dashboard aggregates")
async def get_dashboard(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> DashboardSnapshot:
    # Total mentions across all sources
    mentions = await get_total_mentions(workspace_id)

    # Sentiment breakdown -> positive %
    counts = await get_sentiment_breakdown(workspace_id)
    total = counts.get("total", 0)
    sentiment = round((counts.get("positive", 0) / total) * 100, 1) if total > 0 else 0.0

    # Count active alerts (new + acknowledged, excluding resolved)
    alerts = await count_active_alerts(workspace_id)

    # Engagement = (unique commenters / total comments) * 100
    unique = await get_unique_commenters(workspace_id)
    engagement = round((unique / mentions) * 100, 1) if mentions > 0 else 0.0

    # Weekly trend (7 values Mon-Sun as % of max)
    trend = await get_weekly_trend(workspace_id)

    return DashboardSnapshot(
        mentions=mentions,
        sentiment=sentiment,
        alerts=alerts,
        engagement=engagement,
        trend=trend,
    )


@router.post(
    "/{workspace_id}/analysis/run",
    response_model=AnalysisRunTriggerResponse,
    summary="Run comment analysis for this workspace now",
)
async def trigger_workspace_analysis(
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> AnalysisRunTriggerResponse:
    workspace = await get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    run_id, run_status = await _queue_workspace_analysis(workspace_id, background_tasks, workspace["name"])
    return AnalysisRunTriggerResponse(
        success=True,
        message="Workspace analysis worker queued."
        if run_status == "queued"
        else "Workspace analysis is already running.",
        workspace_id=workspace_id,
        run_id=run_id,
    )


@router.post(
    "/{workspace_id}/analysis/reanalyze",
    response_model=AnalysisRunTriggerResponse,
    summary="Clear existing analysis output and re-run this workspace",
)
async def reanalyze_workspace(
    background_tasks: BackgroundTasks,
    workspace_id: UUID = Path(...),
    _: None = Depends(require_editor),
) -> AnalysisRunTriggerResponse:
    workspace = await get_workspace(workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    await execute(
        """
        DELETE FROM comment_aspect_scores cas
        USING youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN sources s ON s.id = aj.source_id
        WHERE cas.comment_id = yc.id
          AND s.workspace_id = $1
        """,
        workspace_id,
    )
    await execute(
        "DELETE FROM aspect_summaries WHERE workspace_id = $1",
        workspace_id,
    )
    await execute(
        """
        DELETE FROM alerts
        WHERE workspace_id = $1
          AND status != 'resolved'
        """,
        workspace_id,
    )
    await execute(
        """
        UPDATE youtube_comments yc
        SET
            text_cleaned = NULL,
            sentiment_score = NULL,
            sentiment_label = NULL,
            sentiment_confidence = NULL,
            topics = NULL,
            detected_language = NULL,
            text_sentiment_score = NULL,
            image_sentiment_score = NULL,
            combined_sentiment_score = NULL,
            is_spam = FALSE,
            spam_score = 0.0,
            aspect_analysis_completed_at = NULL
        FROM analysis_jobs aj
        JOIN sources s ON s.id = aj.source_id
        WHERE yc.job_id = aj.id
          AND s.workspace_id = $1
        """,
        workspace_id,
    )
    await execute(
        """
        UPDATE analysis_worker_runs
        SET status = 'failed',
            error_message = 'Cancelled because workspace was reset for reanalysis.',
            completed_at = NOW()
        WHERE workspace_id = $1
          AND status IN ('queued', 'running')
        """,
        workspace_id,
    )

    run_id, run_status = await _queue_workspace_analysis(
        workspace_id,
        background_tasks,
        workspace["name"],
    )
    return AnalysisRunTriggerResponse(
        success=True,
        message="Workspace analysis was cleared and queued for reanalysis."
        if run_status == "queued"
        else "Workspace analysis was cleared; an existing worker run is active.",
        workspace_id=workspace_id,
        run_id=run_id,
    )


@router.get(
    "/{workspace_id}/analysis/status",
    response_model=AnalysisStatusOut,
    summary="Get workspace analysis progress",
)
async def get_analysis_status(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> AnalysisStatusOut:
    await cleanup_stale_analysis_runs()

    counts = await fetchrow(
        """
        SELECT
            COUNT(yc.id) AS total_comments,
            COUNT(yc.id) FILTER (
                WHERE yc.text_cleaned IS NOT NULL
                  AND yc.topics IS NOT NULL
                  AND yc.sentiment_label IS NOT NULL
                  AND yc.aspect_analysis_completed_at IS NOT NULL
                  AND NOT EXISTS (
                      SELECT 1
                      FROM aspects a
                      WHERE a.workspace_id = s.workspace_id
                        AND a.is_active = TRUE
                        AND a.updated_at > yc.aspect_analysis_completed_at
                  )
            ) AS processed_comments,
            COUNT(yc.id) FILTER (
                WHERE yc.text_cleaned IS NULL
                   OR yc.topics IS NULL
                   OR yc.sentiment_label IS NULL
                   OR yc.aspect_analysis_completed_at IS NULL
                   OR EXISTS (
                      SELECT 1
                      FROM aspects a
                      WHERE a.workspace_id = s.workspace_id
                        AND a.is_active = TRUE
                        AND a.updated_at > yc.aspect_analysis_completed_at
                   )
            ) AS pending_comments
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN sources s ON s.id = aj.source_id
        WHERE s.workspace_id = $1
        """,
        workspace_id,
    )
    active_run_row = await fetchrow(
        """
        SELECT *
        FROM analysis_worker_runs
        WHERE workspace_id = $1
          AND status IN ('queued', 'running')
        ORDER BY created_at ASC
        LIMIT 1
        """,
        workspace_id,
    )

    return AnalysisStatusOut(
        workspace_id=workspace_id,
        total_comments=int(counts["total_comments"] or 0) if counts else 0,
        processed_comments=int(counts["processed_comments"] or 0) if counts else 0,
        pending_comments=int(counts["pending_comments"] or 0) if counts else 0,
        active_run=AnalysisWorkerRunOut.model_validate(dict(active_run_row))
        if active_run_row
        else None,
    )


@router.get(
    "/{workspace_id}/analysis/runs",
    response_model=list[AnalysisWorkerRunOut],
    summary="List recent analysis worker runs for this workspace",
)
async def list_analysis_runs(
    workspace_id: UUID = Path(...),
    limit: int = Query(5, ge=1, le=25),
    _: None = Depends(require_viewer),
) -> list[AnalysisWorkerRunOut]:
    await cleanup_stale_analysis_runs()

    rows = await fetch(
        """
        SELECT *
        FROM analysis_worker_runs
        WHERE workspace_id = $1
        ORDER BY created_at DESC
        LIMIT $2
        """,
        workspace_id,
        limit,
    )
    return [AnalysisWorkerRunOut.model_validate(dict(row)) for row in rows]


# ─────────────────────────────────────────────────────────────────────────────
# Analytics
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/analytics", response_model=AnalyticsData, summary="Analytics data")
async def get_analytics(
    workspace_id: UUID = Path(...),
    window: str = Query("7d", pattern="^(24h|7d|30d|90d)$"),
    platform: str = Query("all", pattern="^(all|youtube|facebook|instagram)$"),
    _: None = Depends(require_viewer),
) -> AnalyticsData:
    # Topics from extracted comment topics, scoped by selected filters.
    topics_raw = await get_topics_for_workspace(workspace_id, window=window, platform=platform)
    topics = [TopicData(name=r["name"], share=r["share"], mentions=r["mentions"]) for r in topics_raw]

    # Sentiment breakdown
    counts = await get_sentiment_counts(workspace_id, window=window, platform=platform)
    sentiment_breakdown = _build_sentiment_breakdown(counts)

    # Weekly trend
    trend_raw = await get_analytics_weekly_trend(workspace_id, window=window, platform=platform)
    trend = [TrendDataPoint(label=r["label"], value=r["value"]) for r in trend_raw]
    overview, sources, aspects = await asyncio.gather(
        _get_analytics_overview(workspace_id, window, platform),
        _get_source_analytics(workspace_id, window, platform),
        _get_aspect_analytics(workspace_id, platform),
    )

    return AnalyticsData(
        topics=topics,
        sentiment_breakdown=sentiment_breakdown,
        trend=trend,
        overview=overview,
        sources=sources,
        aspects=aspects,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Comments
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/comments", response_model=CommentListResponse, summary="List comments for workspace")
async def list_comments(
    workspace_id: UUID = Path(...),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    sentiment: str = Query("all", pattern="^(all|positive|neutral|negative)$"),
    spam: str = Query("all", pattern="^(all|clean|spam)$"),
    keyword: str | None = Query(None, max_length=200),
    source_id: UUID | None = Query(None),
    sort: str = Query("recent", pattern="^(recent|confidence)$"),
    _: None = Depends(require_viewer),
) -> CommentListResponse:
    """List comments for a workspace with sentiment and spam data."""
    filters = ["s.workspace_id = $1"]
    args: list[object] = [workspace_id]

    if sentiment != "all":
        args.append(sentiment)
        filters.append(f"COALESCE(yc.sentiment_label, 'neutral') = ${len(args)}")

    if spam == "spam":
        filters.append("COALESCE(yc.spam_score, 0) > 0.3")
    elif spam == "clean":
        filters.append("COALESCE(yc.spam_score, 0) <= 0.3")

    if source_id:
        args.append(source_id)
        filters.append(f"s.id = ${len(args)}")

    normalized_keyword = keyword.strip() if keyword else ""
    if normalized_keyword:
        args.append(f"%{normalized_keyword}%")
        filters.append(f"yc.text_original ILIKE ${len(args)}")

    where_sql = " AND ".join(filters)
    count_row = await fetchrow(
        f"""
        SELECT COUNT(*) AS total
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id
            AND p.platform_post_id = aj.target_id
        JOIN sources s ON s.id = p.source_id
        WHERE {where_sql}
        """,
        *args,
    )
    total = int(count_row["total"] or 0) if count_row else 0
    total_pages = max(1, (total + limit - 1) // limit)
    safe_page = min(page, total_pages)
    offset = (safe_page - 1) * limit

    args.extend([limit, offset])
    limit_arg = len(args) - 1
    offset_arg = len(args)
    order_sql = (
        """
        COALESCE(yc.sentiment_confidence, ABS(yc.sentiment_score), 0) DESC,
        ABS(COALESCE(yc.sentiment_score, 0)) DESC,
        yc.created_at DESC
        """
        if sort == "confidence"
        else "yc.created_at DESC"
    )

    rows = await fetch(
        f"""
        SELECT
            yc.id,
            ('Commenter ' || UPPER(SUBSTRING(MD5(yc.id::text), 1, 6))) AS author,
            NULL::text AS author_channel_id,
            'youtube' AS platform,
            yc.text_original AS text,
            COALESCE(yc.sentiment_label, 'neutral') AS sentiment,
            COALESCE(yc.sentiment_confidence, 0) AS sentiment_confidence,
            COALESCE(yc.topics, '{{}}') AS topics,
            COALESCE(yc.spam_score, 0) AS spam_score,
            COALESCE(yc.detected_language, 'en') AS detected_language,
            yc.published_at AS created_at,
            yc.like_count,
            yc.reply_count,
            yc.is_reply,
            COALESCE(
                (
                    SELECT jsonb_agg(aspect_row.item)
                    FROM (
                        SELECT jsonb_build_object(
                                'aspect_id', cas.aspect_id,
                                'aspect_name', a.name,
                                'sentiment', cas.sentiment_label,
                                'confidence', cas.confidence,
                                'score', cas.sentiment_score,
                                'relevant_span', cas.relevant_span
                            ) AS item
                        FROM comment_aspect_scores cas
                        JOIN aspects a ON a.id = cas.aspect_id
                        WHERE cas.comment_id = yc.id
                        ORDER BY a.name
                    ) AS aspect_row
                ),
                '[]'::jsonb
            ) AS aspect_scores
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id
            AND p.platform_post_id = aj.target_id
        JOIN sources s ON s.id = p.source_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ${limit_arg}
        OFFSET ${offset_arg}
        """,
        *args,
    )
    comments = []
    for row in rows:
        item = dict(row)
        if isinstance(item.get("aspect_scores"), str):
            item["aspect_scores"] = json.loads(item["aspect_scores"])
        comments.append(CommentOut.model_validate(item))
    return CommentListResponse(
        data=comments,
        total=total,
        page=safe_page,
        limit=limit,
        total_pages=total_pages,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Alerts
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/{workspace_id}/alerts", response_model=list[AlertOut], summary="List alerts for workspace")
async def list_alerts(
    workspace_id: UUID = Path(...),
    _: None = Depends(require_viewer),
) -> list[AlertOut]:
    rows = await get_alerts_for_workspace(workspace_id)
    return [AlertOut.model_validate(r) for r in rows]


@router.post(
    "/{workspace_id}/alerts/{alert_id}/acknowledge",
    response_model=AlertOut,
    summary="Acknowledge an alert",
)
async def acknowledge_alert_route(
    workspace_id: UUID = Path(...),
    alert_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_editor),
) -> AlertOut:
    # Verify the alert belongs to this workspace
    alert = await get_alert_by_id(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if str(alert["workspace_id"]) != str(workspace_id):
        raise HTTPException(status_code=404, detail="Alert not found in this workspace.")

    row = await acknowledge_alert(alert_id, user_id)
    if not row:
        raise HTTPException(status_code=404, detail="Alert not found.")
    return AlertOut.model_validate(row)


@router.post(
    "/{workspace_id}/alerts/{alert_id}/resolve",
    response_model=AlertOut,
    summary="Resolve an alert",
)
async def resolve_alert_route(
    workspace_id: UUID = Path(...),
    alert_id: UUID = Path(...),
    user_id: UUID = CurrentUser,
    _: None = Depends(require_editor),
) -> AlertOut:
    """Mark an alert as resolved."""
    alert = await get_alert_by_id(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if str(alert["workspace_id"]) != str(workspace_id):
        raise HTTPException(status_code=404, detail="Alert not found in this workspace.")

    row = await resolve_alert(alert_id, user_id)
    if not row:
        raise HTTPException(status_code=404, detail="Alert not found.")
    return AlertOut.model_validate(row)

