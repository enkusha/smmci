# app/models/workspace_schemas.py
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.models.schemas import SocialAccountPublic


# ── Workspace ─────────────────────────────────────────────────────────────────

class WorkspaceCreate(BaseModel):
    name: str
    description: str | None = None

class WorkspaceUpdate(BaseModel):
    name: str | None = None
    description: str | None = None

class WorkspaceOut(BaseModel):
    id: UUID
    owner_id: UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}

class WorkspaceWithRole(WorkspaceOut):
    role: str   # caller's role in this workspace


class BrandAliasCreate(BaseModel):
    alias: str

    @field_validator("alias")
    @classmethod
    def clean_alias(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("alias cannot be empty")
        if len(v) > 120:
            raise ValueError("alias cannot exceed 120 characters")
        return v


class BrandAliasUpdate(BrandAliasCreate):
    pass


class BrandAliasOut(BaseModel):
    id: UUID
    workspace_id: UUID
    alias: str
    created_at: datetime
    model_config = {"from_attributes": True}


class BrandProfileUpdate(BaseModel):
    primary_social_account_id: UUID | None = None


class BrandProfileOut(BaseModel):
    workspace_id: UUID
    primary_social_account: SocialAccountPublic | None
    aliases: list[BrandAliasOut]


class WorkspaceAlertSettingsOut(BaseModel):
    workspace_id: UUID
    negative_sentiment_pct: float
    low_average_sentiment_score: float
    spam_pct: float
    min_comments: int
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class WorkspaceAlertSettingsUpdate(BaseModel):
    negative_sentiment_pct: float | None = None
    low_average_sentiment_score: float | None = None
    spam_pct: float | None = None
    min_comments: int | None = None

    @field_validator("negative_sentiment_pct", "spam_pct")
    @classmethod
    def valid_pct(cls, v: float | None) -> float | None:
        if v is not None and not 0 <= v <= 100:
            raise ValueError("percentage thresholds must be between 0 and 100")
        return v

    @field_validator("low_average_sentiment_score")
    @classmethod
    def valid_score(cls, v: float | None) -> float | None:
        if v is not None and not -1 <= v <= 1:
            raise ValueError("sentiment score threshold must be between -1 and 1")
        return v

    @field_validator("min_comments")
    @classmethod
    def valid_min_comments(cls, v: int | None) -> int | None:
        if v is not None and v < 1:
            raise ValueError("min_comments must be at least 1")
        return v


# ── Members ───────────────────────────────────────────────────────────────────

class InviteMemberRequest(BaseModel):
    email: str
    role: str = "viewer"

    @field_validator("role")
    @classmethod
    def valid_role(cls, v: str) -> str:
        if v not in ("owner", "editor", "viewer"):
            raise ValueError("role must be owner, editor, or viewer")
        return v

class MemberOut(BaseModel):
    user_id: UUID
    email: str
    display_name: str | None
    role: str
    joined_at: datetime
    model_config = {"from_attributes": True}


# ── Sources ───────────────────────────────────────────────────────────────────

class SourceCreate(BaseModel):
    # A channel URL (@handle, /channel/, /c/, /user/) or a single video link
    # (watch?v=, youtu.be/, /shorts/, /live/). The type is detected automatically.
    channel_url: str
    platform: str = "youtube"
    ingest_interval_hours: int = 24
    # Channel defaults below. For a video link the route uses 1 video and,
    # unless max_comments_per_video is sent explicitly, 1000 comments.
    max_videos_per_run: int = 5
    max_comments_per_video: int = 50

    @field_validator("platform")
    @classmethod
    def valid_platform(cls, v: str) -> str:
        if v not in ("youtube", "instagram", "facebook"):
            raise ValueError("platform must be youtube, instagram, or facebook")
        return v

    @field_validator("ingest_interval_hours")
    @classmethod
    def valid_interval(cls, v: int) -> int:
        if v < 1:
            raise ValueError("ingest_interval_hours must be >= 1")
        return v

class SourceUpdate(BaseModel):
    ingest_interval_hours: int | None = None
    max_videos_per_run: int | None = None
    max_comments_per_video: int | None = None
    status: str | None = None

class SourceUpdate(BaseModel):
    ingest_interval_hours: int | None = None
    max_videos_per_run: int | None = None
    max_comments_per_video: int | None = None
    status: str | None = None

class SourceOut(BaseModel):
    id: UUID
    workspace_id: UUID
    platform: str
    platform_channel_id: str | None
    channel_url: str
    channel_name: str | None
    channel_thumbnail: str | None
    source_type: str = "channel"
    platform_video_id: str | None = None
    video_title: str | None = None
    status: str
    status_reason: str | None
    ingest_interval_hours: int
    max_videos_per_run: int
    max_comments_per_video: int
    last_ingested_at: datetime | None
    next_ingest_at: datetime | None
    post_count: int = 0
    comment_count: int = 0
    is_due: bool = False
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


# ── Aspects ───────────────────────────────────────────────────────────────────

class AspectCreate(BaseModel):
    name: str
    description: str | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        # Strip stray list punctuation ("song music," -> "song music").
        v = v.strip().strip(",;.").strip().lower()
        if not v:
            raise ValueError("aspect name cannot be empty")
        if len(v) > 100:
            raise ValueError("aspect name cannot exceed 100 characters")
        return v

class AspectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    is_active: bool | None = None

class AspectOut(BaseModel):
    id: UUID
    workspace_id: UUID
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Aspect Summaries (dashboard) ──────────────────────────────────────────────

class AspectSummaryOut(BaseModel):
    aspect_id: UUID
    aspect_name: str
    source_id: UUID
    channel_name: str | None
    total_mentions: int
    positive_count: int
    neutral_count: int
    negative_count: int
    avg_score: float | None
    positive_pct: float | None = None
    negative_pct: float | None = None
    last_computed_at: datetime
    model_config = {"from_attributes": True}


class AspectSentimentExampleOut(BaseModel):
    comment_id: UUID
    aspect_id: UUID
    aspect_name: str
    sentiment: str
    confidence: float
    score: float
    text: str
    author: str
    source: str | None
    created_at: datetime | None
    model_config = {"from_attributes": True}


class AspectSentimentExamplesOut(BaseModel):
    aspect_id: UUID
    aspect_name: str
    positive: AspectSentimentExampleOut | None = None
    negative: AspectSentimentExampleOut | None = None


# ── Alerts ───────────────────────────────────────────────────────────────────

class AlertOut(BaseModel):
    id: UUID
    workspace_id: UUID
    title: str
    message: str | None
    detail: str | None
    severity: str  # 'low' | 'medium' | 'high'
    status: str   # 'new' | 'acknowledged' | 'resolved'
    source: str | None
    created_at: datetime
    acknowledged_at: datetime | None
    model_config = {"from_attributes": True}


# ── Dashboard Snapshot ───────────────────────────────────────────────────────

class DashboardSnapshot(BaseModel):
    mentions: int       # total comments across all sources
    sentiment: float    # % positive (0-100)
    alerts: int         # count of active (new) alerts
    engagement: float  # engagement rate %
    trend: list[float] # 7 values for Mon-Sun, % of max activity


# ── Analytics ────────────────────────────────────────────────────────────────

class TopicData(BaseModel):
    name: str
    share: float    # percentage share
    mentions: int

class SentimentBreakdownItem(BaseModel):
    label: str      # e.g. "Positive"
    value: float    # percentage 0-100
    color: str      # Tailwind gradient class

class TrendDataPoint(BaseModel):
    label: str   # e.g. "Mon"
    value: float # percentage

class AnalyticsOverview(BaseModel):
    total_comments: int
    analyzed_comments: int
    pending_comments: int
    analysis_coverage_pct: float
    positive_count: int
    neutral_count: int
    negative_count: int
    average_sentiment_score: float
    spam_count: int
    spam_pct: float
    unique_commenters: int
    active_sources: int
    total_sources: int
    active_alerts: int
    aspects_scored: int


class SourceAnalytics(BaseModel):
    source_id: UUID
    channel_name: str | None
    platform: str
    total_comments: int
    analyzed_comments: int
    positive_count: int
    neutral_count: int
    negative_count: int
    average_sentiment_score: float
    spam_count: int


class AspectAnalytics(BaseModel):
    aspect_id: UUID
    aspect_name: str
    total_mentions: int
    positive_count: int
    neutral_count: int
    negative_count: int
    avg_score: float
    positive_pct: float
    negative_pct: float


class AnalyticsData(BaseModel):
    topics: list[TopicData]
    sentiment_breakdown: list[SentimentBreakdownItem]
    trend: list[TrendDataPoint]
    overview: AnalyticsOverview = Field(
        default_factory=lambda: AnalyticsOverview(
            total_comments=0,
            analyzed_comments=0,
            pending_comments=0,
            analysis_coverage_pct=0.0,
            positive_count=0,
            neutral_count=0,
            negative_count=0,
            average_sentiment_score=0.0,
            spam_count=0,
            spam_pct=0.0,
            unique_commenters=0,
            active_sources=0,
            total_sources=0,
            active_alerts=0,
            aspects_scored=0,
        )
    )
    sources: list[SourceAnalytics] = Field(default_factory=list)
    aspects: list[AspectAnalytics] = Field(default_factory=list)


# ── Comments ─────────────────────────────────────────────────────────────────

class CommentAspectScoreOut(BaseModel):
    aspect_id: UUID
    aspect_name: str
    sentiment: str
    confidence: float | None
    score: float
    relevant_span: str | None = None


class CommentOut(BaseModel):
    id: UUID
    author: str
    author_channel_id: str | None
    platform: str
    text: str
    sentiment: str
    sentiment_confidence: float
    topics: list[str]
    spam_score: float
    detected_language: str
    created_at: datetime
    like_count: int
    reply_count: int
    is_reply: bool
    aspect_scores: list[CommentAspectScoreOut] = []


class CommentListResponse(BaseModel):
    data: list[CommentOut]
    total: int
    page: int
    limit: int
    total_pages: int


class SourceIngestionTriggerResponse(BaseModel):
    success: bool
    message: str
    source_id: UUID


class AnalysisRunTriggerResponse(BaseModel):
    success: bool
    message: str
    workspace_id: UUID
    run_id: UUID


class AnalysisWorkerRunOut(BaseModel):
    id: UUID
    workspace_id: UUID | None
    workspace_name: str | None
    status: str
    processed_count: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AnalysisStatusOut(BaseModel):
    workspace_id: UUID
    total_comments: int
    processed_comments: int
    pending_comments: int
    active_run: AnalysisWorkerRunOut | None = None


# ── ABSA Narrative Summary ─────────────────────────────────────────────────────

class AbsaSummaryOut(BaseModel):
    source_id: UUID
    summary: str
    generated_at: datetime
    llm_model: str | None
    model_config = {"from_attributes": True}


# ── Source run progress ───────────────────────────────────────────────────────

class SourceProgressOut(BaseModel):
    source_id: UUID
    # queued | collecting | analysing | waiting | done | empty | failed
    stage: str
    run_error: str | None = None
    comments_total: int = 0
    comments_analysed: int = 0
    percent: int | None = None          # analysed / total; None while collecting
    analysis_active: bool = False       # an analysis run is queued/running for the workspace
    run_state_at: datetime | None = None
