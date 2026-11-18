"""
Unit tests for app/models/workspace_schemas.py
"""
import pytest
from uuid import uuid4
from datetime import datetime, timezone
from pydantic import ValidationError

from app.models.workspace_schemas import (
    WorkspaceCreate,
    WorkspaceUpdate,
    WorkspaceOut,
    WorkspaceWithRole,
    InviteMemberRequest,
    MemberOut,
    SourceCreate,
    SourceUpdate,
    SourceOut,
    AspectCreate,
    AspectUpdate,
    AspectOut,
    AspectSummaryOut,
    AlertOut,
    DashboardSnapshot,
    TopicData,
    SentimentBreakdownItem,
    TrendDataPoint,
    AnalyticsData,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def now():
    return datetime.now(timezone.utc)


def make_workspace_out(**overrides) -> dict:
    base = {
        "id": uuid4(),
        "owner_id": uuid4(),
        "name": "Test Workspace",
        "description": "A workspace",
        "is_active": True,
        "created_at": now(),
        "updated_at": now(),
    }
    return {**base, **overrides}


def make_source_out(**overrides) -> dict:
    base = {
        "id": uuid4(),
        "workspace_id": uuid4(),
        "platform": "youtube",
        "platform_channel_id": "UCxxxxxxxx",
        "channel_url": "https://youtube.com/@testchannel",
        "channel_name": "Test Channel",
        "channel_thumbnail": None,
        "status": "active",
        "status_reason": None,
        "ingest_interval_hours": 24,
        "max_videos_per_run": 5,
        "max_comments_per_video": 50,
        "last_ingested_at": None,
        "next_ingest_at": None,
        "created_at": now(),
        "updated_at": now(),
    }
    return {**base, **overrides}


# ── WorkspaceCreate ───────────────────────────────────────────────────────────

class TestWorkspaceCreate:

    def test_valid_with_name_only(self):
        ws = WorkspaceCreate(name="My Workspace")
        assert ws.name == "My Workspace"
        assert ws.description is None

    def test_valid_with_description(self):
        ws = WorkspaceCreate(name="My Workspace", description="Some info")
        assert ws.description == "Some info"

    def test_missing_name_raises(self):
        with pytest.raises(ValidationError):
            WorkspaceCreate()


# ── WorkspaceUpdate ───────────────────────────────────────────────────────────

class TestWorkspaceUpdate:

    def test_all_fields_optional(self):
        """WorkspaceUpdate should allow empty / partial payloads."""
        update = WorkspaceUpdate()
        assert update.name is None
        assert update.description is None

    def test_partial_update_name_only(self):
        update = WorkspaceUpdate(name="Renamed")
        assert update.name == "Renamed"


# ── WorkspaceOut ──────────────────────────────────────────────────────────────

class TestWorkspaceOut:

    def test_valid_workspace_out(self):
        ws = WorkspaceOut(**make_workspace_out())
        assert ws.is_active is True

    def test_description_can_be_none(self):
        ws = WorkspaceOut(**make_workspace_out(description=None))
        assert ws.description is None

    def test_orm_mode_enabled(self):
        assert WorkspaceOut.model_config.get("from_attributes") is True

    def test_missing_id_raises(self):
        payload = make_workspace_out()
        del payload["id"]
        with pytest.raises(ValidationError):
            WorkspaceOut(**payload)


# ── WorkspaceWithRole ─────────────────────────────────────────────────────────

class TestWorkspaceWithRole:

    def test_valid_with_role(self):
        ws = WorkspaceWithRole(**make_workspace_out(), role="owner")
        assert ws.role == "owner"

    def test_missing_role_raises(self):
        with pytest.raises(ValidationError):
            WorkspaceWithRole(**make_workspace_out())


# ── InviteMemberRequest ───────────────────────────────────────────────────────

class TestInviteMemberRequest:

    def test_valid_invite_default_role(self):
        req = InviteMemberRequest(email="member@example.com")
        assert req.role == "viewer"

    def test_valid_roles(self):
        for role in ("owner", "editor", "viewer"):
            req = InviteMemberRequest(email="a@b.com", role=role)
            assert req.role == role

    def test_invalid_role_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            InviteMemberRequest(email="a@b.com", role="superadmin")
        assert "owner, editor, or viewer" in str(exc_info.value)

    def test_missing_email_raises(self):
        with pytest.raises(ValidationError):
            InviteMemberRequest()

    def test_empty_role_string_raises(self):
        with pytest.raises(ValidationError):
            InviteMemberRequest(email="a@b.com", role="")


# ── MemberOut ─────────────────────────────────────────────────────────────────

class TestMemberOut:

    def test_valid_member_out(self):
        member = MemberOut(
            user_id=uuid4(),
            email="m@b.com",
            display_name="Alice",
            role="editor",
            joined_at=now(),
        )
        assert member.role == "editor"

    def test_display_name_optional(self):
        member = MemberOut(
            user_id=uuid4(), email="m@b.com", display_name=None, role="viewer", joined_at=now()
        )
        assert member.display_name is None

    def test_orm_mode_enabled(self):
        assert MemberOut.model_config.get("from_attributes") is True


# ── SourceCreate ──────────────────────────────────────────────────────────────

class TestSourceCreate:

    def test_valid_defaults(self):
        src = SourceCreate(channel_url="https://youtube.com/@chan")
        assert src.platform == "youtube"
        assert src.ingest_interval_hours == 24
        assert src.max_videos_per_run == 5
        assert src.max_comments_per_video == 50

    def test_valid_custom_values(self):
        src = SourceCreate(
            channel_url="https://youtube.com/@chan",
            platform="youtube",
            ingest_interval_hours=6,
            max_videos_per_run=20,
            max_comments_per_video=200,
        )
        assert src.ingest_interval_hours == 6

    def test_invalid_platform_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            SourceCreate(channel_url="https://youtube.com/@chan", platform="tiktok")
        assert "youtube, instagram, or facebook" in str(exc_info.value)

    def test_interval_zero_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            SourceCreate(channel_url="https://youtube.com/@chan", ingest_interval_hours=0)
        assert ">= 1" in str(exc_info.value)

    def test_interval_negative_raises(self):
        with pytest.raises(ValidationError):
            SourceCreate(channel_url="https://youtube.com/@chan", ingest_interval_hours=-5)

    def test_interval_boundary_exactly_1(self):
        src = SourceCreate(channel_url="https://youtube.com/@chan", ingest_interval_hours=1)
        assert src.ingest_interval_hours == 1

    def test_missing_channel_url_raises(self):
        with pytest.raises(ValidationError):
            SourceCreate()

    @pytest.mark.parametrize("platform", ["youtube", "instagram", "facebook"])
    def test_all_valid_platforms(self, platform):
        src = SourceCreate(channel_url="https://example.com/@chan", platform=platform)
        assert src.platform == platform


# ── SourceUpdate ──────────────────────────────────────────────────────────────

class TestSourceUpdate:

    def test_all_fields_optional(self):
        update = SourceUpdate()
        assert update.ingest_interval_hours is None
        assert update.status is None

    def test_partial_update(self):
        update = SourceUpdate(status="paused")
        assert update.status == "paused"


# ── AspectCreate ──────────────────────────────────────────────────────────────

class TestAspectCreate:

    def test_valid_aspect(self):
        aspect = AspectCreate(name="  Audio Quality  ")
        assert aspect.name == "audio quality"  # stripped + lowercased

    def test_name_is_stripped_and_lowercased(self):
        aspect = AspectCreate(name="  VIDEO QUALITY  ")
        assert aspect.name == "video quality"

    def test_empty_name_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            AspectCreate(name="   ")
        assert "cannot be empty" in str(exc_info.value)

    def test_name_too_long_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            AspectCreate(name="a" * 101)
        assert "100 characters" in str(exc_info.value)

    def test_name_exactly_100_chars_passes(self):
        aspect = AspectCreate(name="a" * 100)
        assert len(aspect.name) == 100

    def test_description_optional(self):
        aspect = AspectCreate(name="pricing")
        assert aspect.description is None

    def test_missing_name_raises(self):
        with pytest.raises(ValidationError):
            AspectCreate()


# ── AspectUpdate ──────────────────────────────────────────────────────────────

class TestAspectUpdate:

    def test_all_optional(self):
        update = AspectUpdate()
        assert update.name is None
        assert update.is_active is None

    def test_deactivate(self):
        update = AspectUpdate(is_active=False)
        assert update.is_active is False


# ── DashboardSnapshot ─────────────────────────────────────────────────────────

class TestDashboardSnapshot:

    def test_valid_snapshot(self):
        snap = DashboardSnapshot(
            mentions=1500,
            sentiment=72.5,
            alerts=3,
            engagement=4.2,
            trend=[10.0, 20.0, 30.0, 25.0, 40.0, 35.0, 50.0],
        )
        assert snap.mentions == 1500
        assert len(snap.trend) == 7

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            DashboardSnapshot(mentions=100, sentiment=50.0, alerts=0)

    def test_trend_can_be_empty_list(self):
        snap = DashboardSnapshot(mentions=0, sentiment=0.0, alerts=0, engagement=0.0, trend=[])
        assert snap.trend == []


# ── AnalyticsData ─────────────────────────────────────────────────────────────

class TestAnalyticsData:

    def test_valid_analytics(self):
        data = AnalyticsData(
            topics=[TopicData(name="pricing", share=45.0, mentions=900)],
            sentiment_breakdown=[
                SentimentBreakdownItem(label="Positive", value=60.0, color="green-500")
            ],
            trend=[TrendDataPoint(label="Mon", value=10.5)],
        )
        assert data.topics[0].name == "pricing"
        assert data.sentiment_breakdown[0].value == 60.0
        assert data.trend[0].label == "Mon"

    def test_empty_lists_are_valid(self):
        data = AnalyticsData(topics=[], sentiment_breakdown=[], trend=[])
        assert data.topics == []

    def test_missing_required_field_raises(self):
        with pytest.raises(ValidationError):
            AnalyticsData(topics=[], trend=[])  # missing sentiment_breakdown
