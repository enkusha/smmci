from __future__ import annotations

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx

from app.main import app
from app.middleware.auth import get_current_user_id
from app.middleware.workspace_access import _get_workspace_role
from app.models.ingestion_models import IngestionResult
from app.models.workspace_schemas import AnalyticsOverview
from app.services.analysis_pipeline.clustering import (
    extract_topic_candidates_from_text,
    normalise_topic_keywords,
)
from app.services.analytics_repository import get_topics_for_workspace
from app.workers.analysis_worker import (
    _aspect_score,
    _claim_next_queued_run,
    _claim_worker_run,
    _generate_source_alerts,
    _refresh_aspect_summaries,
    _upsert_comment_aspect_scores,
)


USER_ID = UUID("11111111-1111-1111-1111-111111111111")


async def authenticated_user() -> UUID:
    return USER_ID


async def owner_role() -> str:
    return "owner"


def source_row(source_id: UUID, workspace_id: UUID) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": source_id,
        "workspace_id": workspace_id,
        "platform": "youtube",
        "platform_channel_id": None,
        "channel_url": "https://www.youtube.com/@example",
        "channel_name": None,
        "channel_thumbnail": None,
        "status": "pending_validation",
        "status_reason": None,
        "ingest_interval_hours": 24,
        "max_videos_per_run": 5,
        "max_comments_per_video": 50,
        "last_ingested_at": None,
        "next_ingest_at": None,
        "created_at": now,
        "updated_at": now,
    }


def social_account_row(account_id: UUID, user_id: UUID) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": account_id,
        "user_id": user_id,
        "platform": "youtube",
        "platform_user_id": "UC_BRAND",
        "platform_username": "@brand",
        "platform_email": "owner@example.com",
        "avatar_url": None,
        "token_type": "Bearer",
        "scope": "youtube.readonly",
        "expires_at": None,
        "is_active": True,
        "connected_at": now,
        "last_refreshed_at": now,
        "disconnected_at": None,
        "created_at": now,
        "updated_at": now,
    }


def workspace_row(workspace_id: UUID, owner_id: UUID) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": workspace_id,
        "owner_id": owner_id,
        "name": "AK47",
        "description": "Brand monitoring",
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }


def aspect_row(aspect_id: UUID, workspace_id: UUID, *, is_active: bool = True) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": aspect_id,
        "workspace_id": workspace_id,
        "name": "pricing",
        "description": "Price and value comments",
        "is_active": is_active,
        "created_at": now,
    }


class ApiContractTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        app.dependency_overrides.clear()
        transport = httpx.ASGITransport(app=app)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        app.dependency_overrides.clear()

    async def test_auth_me_requires_login(self) -> None:
        response = await self.client.get("/auth/me")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "You must be logged in to perform this action.")

    async def test_register_rejects_weak_password_before_db_work(self) -> None:
        response = await self.client.post(
            "/auth/register",
            json={
                "email": "new@example.com",
                "password": "password",
                "display_name": "New User",
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("Password must contain at least one uppercase letter", response.text)

    async def test_status_reports_analysis_backlog(self) -> None:
        with (
            patch(
                "app.main.fetchrow",
                new=AsyncMock(
                    side_effect=[
                        {"ok": 1},
                        {
                            "total": 2,
                            "active": 1,
                            "pending_validation": 1,
                            "error": 0,
                            "due": 1,
                        },
                        {
                            "posts": 10,
                            "comments": 100,
                            "comments_last_24h": 25,
                        },
                        {
                            "processed_comments": 40,
                            "pending_comments": 60,
                        },
                    ]
                ),
            ),
            patch(
                "app.main.scheduler_status",
                return_value={"enabled": False, "running": False, "jobs": []},
            ),
        ):
            response = await self.client.get("/status")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["analysis"]["processed_comments"], 40)
        self.assertEqual(body["analysis"]["pending_comments"], 60)
        self.assertEqual(body["sources"]["due"], 1)

    async def test_create_workspace_requires_connected_social_account(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user

        with (
            patch("app.routes.workspaces.get_user_social_accounts", new=AsyncMock(return_value=[])),
            patch("app.routes.workspaces.create_workspace", new=AsyncMock()) as create_workspace,
        ):
            response = await self.client.post(
                "/workspaces",
                json={"name": "AK47", "description": "Brand monitoring"},
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["detail"],
            "Connect a social media account before creating a workspace.",
        )
        create_workspace.assert_not_awaited()

    async def test_create_workspace_succeeds_after_social_account_connected(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user

        workspace_id = uuid4()
        row = workspace_row(workspace_id, USER_ID)

        with (
            patch(
                "app.routes.workspaces.get_user_social_accounts",
                new=AsyncMock(return_value=[social_account_row(uuid4(), USER_ID)]),
            ),
            patch("app.routes.workspaces.create_workspace", new=AsyncMock(return_value=row)) as create_workspace,
        ):
            response = await self.client.post(
                "/workspaces",
                json={"name": "AK47", "description": "Brand monitoring"},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], str(workspace_id))
        create_workspace.assert_awaited_once_with(USER_ID, "AK47", "Brand monitoring")

    async def test_add_source_returns_pending_source_contract(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        created_source = source_row(uuid4(), workspace_id)

        with (
            patch("app.routes.workspaces.create_source", new=AsyncMock(return_value=created_source)) as create_source,
            patch("app.routes.workspaces._resolve_and_activate_source", new=AsyncMock()),
        ):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/sources",
                json={"channel_url": "https://www.youtube.com/@example"},
            )

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["workspace_id"], str(workspace_id))
        self.assertEqual(body["status"], "pending_validation")
        self.assertEqual(body["channel_url"], "https://www.youtube.com/@example")
        create_source.assert_awaited_once()

    async def test_list_sources_includes_ingestion_visibility_fields(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        row = source_row(uuid4(), workspace_id)
        row.update(
            {
                "status": "active",
                "post_count": 4,
                "comment_count": 120,
                "is_due": True,
            }
        )

        with patch(
            "app.routes.workspaces.get_sources_for_workspace",
            new=AsyncMock(return_value=[row]),
        ):
            response = await self.client.get(f"/workspaces/{workspace_id}/sources")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body[0]["post_count"], 4)
        self.assertEqual(body[0]["comment_count"], 120)
        self.assertTrue(body[0]["is_due"])

    async def test_trigger_source_ingestion_queues_active_source(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        source_id = uuid4()
        row = source_row(source_id, workspace_id)
        row.update(
            {
                "status": "active",
                "platform_channel_id": "UC123",
            }
        )

        with (
            patch("app.routes.workspaces.get_source", new=AsyncMock(return_value=row)),
            patch("app.routes.workspaces.set_source_run_state", new=AsyncMock()) as set_state,
            patch("app.routes.workspaces.run_source_ingestion", new=AsyncMock()) as run_source,
        ):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/sources/{source_id}/ingest",
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["source_id"], str(source_id))
        set_state.assert_awaited_once_with(source_id, "queued")
        run_source.assert_awaited_once_with(row)

    async def test_trigger_source_ingestion_rejects_inactive_source(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        source_id = uuid4()
        row = source_row(source_id, workspace_id)

        with patch("app.routes.workspaces.get_source", new=AsyncMock(return_value=row)):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/sources/{source_id}/ingest",
            )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["detail"],
            "Source must be active before ingestion can run.",
        )

    async def test_trigger_workspace_analysis_queues_worker(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        run_id = uuid4()
        with (
            patch("app.routes.workspaces.get_workspace", new=AsyncMock(return_value={"id": workspace_id, "name": "AK47"})),
            patch("app.routes.workspaces.queue_analysis_run_for_workspace", new=AsyncMock(return_value=(run_id, "queued"))) as queue_run,
            patch("app.routes.workspaces.launch_analysis_worker_once", new=AsyncMock()) as run_worker,
        ):
            response = await self.client.post(f"/workspaces/{workspace_id}/analysis/run")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["workspace_id"], str(workspace_id))
        self.assertEqual(body["run_id"], str(run_id))
        queue_run.assert_awaited_once_with(workspace_id, "AK47")
        # The run is only queued; the persistent analysis worker claims it
        # (no one-off worker process is started by the API any more).
        run_worker.assert_not_awaited()

    async def test_create_aspect_queues_workspace_analysis(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        aspect_id = uuid4()
        run_id = uuid4()
        row = aspect_row(aspect_id, workspace_id)

        with (
            patch("app.routes.workspaces.create_aspect", new=AsyncMock(return_value=row)) as create_aspect,
            patch("app.routes.workspaces.queue_analysis_run_for_workspace", new=AsyncMock(return_value=(run_id, "queued"))) as queue_run,
            patch("app.routes.workspaces.launch_analysis_worker_once", new=AsyncMock()) as run_worker,
        ):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/aspects",
                json={"name": "Pricing", "description": "Price and value comments"},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], str(aspect_id))
        create_aspect.assert_awaited_once_with(
            workspace_id,
            "pricing",
            "Price and value comments",
            USER_ID,
        )
        queue_run.assert_awaited_once_with(workspace_id, None)
        # The run is only queued; the persistent analysis worker claims it
        # (no one-off worker process is started by the API any more).
        run_worker.assert_not_awaited()

    async def test_update_active_aspect_queues_workspace_analysis(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        aspect_id = uuid4()
        run_id = uuid4()
        row = aspect_row(aspect_id, workspace_id, is_active=True)

        with (
            patch("app.routes.workspaces.update_aspect", new=AsyncMock(return_value=row)) as update_aspect,
            patch("app.routes.workspaces.queue_analysis_run_for_workspace", new=AsyncMock(return_value=(run_id, "queued"))) as queue_run,
            patch("app.routes.workspaces.launch_analysis_worker_once", new=AsyncMock()) as run_worker,
        ):
            response = await self.client.patch(
                f"/workspaces/{workspace_id}/aspects/{aspect_id}",
                json={"description": "Updated description", "is_active": True},
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["is_active"])
        update_aspect.assert_awaited_once_with(aspect_id, None, "Updated description", True)
        queue_run.assert_awaited_once_with(workspace_id, None)
        # The run is only queued; the persistent analysis worker claims it
        # (no one-off worker process is started by the API any more).
        run_worker.assert_not_awaited()

    async def test_deactivated_aspect_does_not_queue_workspace_analysis(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        aspect_id = uuid4()
        row = aspect_row(aspect_id, workspace_id, is_active=False)

        with (
            patch("app.routes.workspaces.update_aspect", new=AsyncMock(return_value=row)) as update_aspect,
            patch("app.routes.workspaces.queue_analysis_run_for_workspace", new=AsyncMock()) as queue_run,
            patch("app.routes.workspaces.launch_analysis_worker_once", new=AsyncMock()) as run_worker,
        ):
            response = await self.client.patch(
                f"/workspaces/{workspace_id}/aspects/{aspect_id}",
                json={"is_active": False},
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_active"])
        update_aspect.assert_awaited_once_with(aspect_id, None, None, False)
        queue_run.assert_not_awaited()
        run_worker.assert_not_awaited()

    async def test_get_aspect_examples_groups_strongest_positive_and_negative(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        aspect_id = uuid4()
        positive_comment_id = uuid4()
        negative_comment_id = uuid4()
        now = datetime.now(timezone.utc)

        with patch(
            "app.routes.workspaces.fetch",
            new=AsyncMock(
                return_value=[
                    {
                        "comment_id": negative_comment_id,
                        "aspect_id": aspect_id,
                        "aspect_name": "pricing",
                        "sentiment": "negative",
                        "confidence": 0.93,
                        "score": -0.93,
                        "text": "The subscription is too expensive now.",
                        "author": "Reviewer A",
                        "source": "Demo Channel",
                        "created_at": now,
                        "rank": 1,
                    },
                    {
                        "comment_id": positive_comment_id,
                        "aspect_id": aspect_id,
                        "aspect_name": "pricing",
                        "sentiment": "positive",
                        "confidence": 0.89,
                        "score": 0.89,
                        "text": "The value for the price is excellent.",
                        "author": "Reviewer B",
                        "source": "Demo Channel",
                        "created_at": now,
                        "rank": 1,
                    },
                ],
            ),
        ):
            response = await self.client.get(f"/workspaces/{workspace_id}/aspect-examples")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body), 1)
        self.assertEqual(body[0]["aspect_name"], "pricing")
        self.assertEqual(body[0]["positive"]["comment_id"], str(positive_comment_id))
        self.assertEqual(body[0]["positive"]["text"], "The value for the price is excellent.")
        self.assertEqual(body[0]["negative"]["comment_id"], str(negative_comment_id))
        self.assertEqual(body[0]["negative"]["confidence"], 0.93)

    async def test_list_analysis_runs_returns_recent_runs(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        run_id = uuid4()
        now = datetime.now(timezone.utc)
        with patch(
            "app.routes.workspaces.fetch",
            new=AsyncMock(
                return_value=[
                    {
                        "id": run_id,
                        "workspace_id": workspace_id,
                        "workspace_name": "AK47",
                        "status": "completed",
                        "processed_count": 42,
                        "error_message": None,
                        "started_at": now,
                        "completed_at": now,
                        "created_at": now,
                        "updated_at": now,
                    }
                ]
            ),
        ):
            response = await self.client.get(f"/workspaces/{workspace_id}/analysis/runs")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body[0]["id"], str(run_id))
        self.assertEqual(body[0]["status"], "completed")
        self.assertEqual(body[0]["processed_count"], 42)

    async def test_alert_settings_can_be_read_and_updated(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        now = datetime.now(timezone.utc)
        settings = {
            "workspace_id": workspace_id,
            "negative_sentiment_pct": 35.0,
            "low_average_sentiment_score": -0.25,
            "spam_pct": 20.0,
            "min_comments": 8,
            "created_at": now,
            "updated_at": now,
        }
        updated = {
            **settings,
            "negative_sentiment_pct": 30.0,
            "spam_pct": 15.0,
        }

        with patch("app.routes.workspaces.get_alert_settings", new=AsyncMock(return_value=settings)):
            response = await self.client.get(f"/workspaces/{workspace_id}/alert-settings")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["negative_sentiment_pct"], 35.0)
        self.assertEqual(response.json()["min_comments"], 8)

        with (
            patch("app.routes.workspaces.update_alert_settings", new=AsyncMock(return_value=updated)) as update_settings,
            patch("app.routes.workspaces.fetch", new=AsyncMock(return_value=[])),
            patch("app.routes.workspaces._generate_source_alerts", new=AsyncMock()) as generate_alerts,
        ):
            response = await self.client.patch(
                f"/workspaces/{workspace_id}/alert-settings",
                json={"negative_sentiment_pct": 30.0, "spam_pct": 15.0},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["negative_sentiment_pct"], 30.0)
        self.assertEqual(response.json()["spam_pct"], 15.0)
        update_settings.assert_awaited_once_with(
            workspace_id=workspace_id,
            negative_sentiment_pct=30.0,
            low_average_sentiment_score=None,
            spam_pct=15.0,
            min_comments=None,
        )
        generate_alerts.assert_not_awaited()

    async def test_brand_profile_can_select_connected_youtube_account_and_aliases(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        account_id = uuid4()
        alias_id = uuid4()
        now = datetime.now(timezone.utc)
        account = {
            "id": account_id,
            "user_id": USER_ID,
            "platform": "youtube",
            "platform_user_id": "UC_BRAND",
            "platform_username": "@brand",
            "platform_email": "owner@example.com",
            "avatar_url": None,
            "token_type": "Bearer",
            "scope": "youtube.readonly",
            "expires_at": None,
            "is_active": True,
            "connected_at": now,
            "last_refreshed_at": now,
            "disconnected_at": None,
            "created_at": now,
            "updated_at": now,
        }
        profile = {
            "workspace_id": workspace_id,
            "primary_social_account": account,
            "aliases": [
                {
                    "id": alias_id,
                    "workspace_id": workspace_id,
                    "alias": "Brand Product",
                    "created_at": now,
                }
            ],
        }

        with patch("app.routes.workspaces.get_brand_profile", new=AsyncMock(return_value=profile)):
            response = await self.client.get(f"/workspaces/{workspace_id}/brand-profile")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["primary_social_account"]["platform_user_id"], "UC_BRAND")
        self.assertEqual(body["aliases"][0]["alias"], "Brand Product")

        with (
            patch("app.routes.workspaces.set_brand_social_account", new=AsyncMock(return_value=profile)) as set_brand,
            patch("app.routes.workspaces._queue_workspace_analysis", new=AsyncMock()) as queue_analysis,
        ):
            response = await self.client.patch(
                f"/workspaces/{workspace_id}/brand-profile",
                json={"primary_social_account_id": str(account_id)},
            )

        self.assertEqual(response.status_code, 200)
        set_brand.assert_awaited_once_with(
            workspace_id=workspace_id,
            user_id=USER_ID,
            account_id=account_id,
        )
        queue_analysis.assert_awaited_once()

        with (
            patch(
                "app.routes.workspaces.create_brand_alias",
                new=AsyncMock(return_value=profile["aliases"][0]),
            ) as create_alias,
            patch("app.routes.workspaces._queue_workspace_analysis", new=AsyncMock()) as queue_analysis,
        ):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/brand-aliases",
                json={"alias": "Brand Product"},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["alias"], "Brand Product")
        create_alias.assert_awaited_once_with(workspace_id, "Brand Product")
        queue_analysis.assert_awaited_once()

        updated_alias = {**profile["aliases"][0], "alias": "Brand Product Updated"}
        with (
            patch(
                "app.routes.workspaces.update_brand_alias",
                new=AsyncMock(return_value=updated_alias),
            ) as update_alias,
            patch("app.routes.workspaces._queue_workspace_analysis", new=AsyncMock()) as queue_analysis,
        ):
            response = await self.client.patch(
                f"/workspaces/{workspace_id}/brand-aliases/{alias_id}",
                json={"alias": "Brand Product Updated"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["alias"], "Brand Product Updated")
        update_alias.assert_awaited_once_with(
            workspace_id,
            alias_id,
            "Brand Product Updated",
        )
        queue_analysis.assert_awaited_once()

        with (
            patch("app.routes.workspaces.delete_brand_alias", new=AsyncMock(return_value=True)) as delete_alias,
            patch("app.routes.workspaces._queue_workspace_analysis", new=AsyncMock()) as queue_analysis,
        ):
            response = await self.client.delete(f"/workspaces/{workspace_id}/brand-aliases/{alias_id}")

        self.assertEqual(response.status_code, 204)
        delete_alias.assert_awaited_once_with(workspace_id, alias_id)
        queue_analysis.assert_awaited_once()

    async def test_post_ingestion_uses_authenticated_source_account(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        source_id = uuid4()

        with (
            patch(
                "app.routes.ingestion.get_social_account_with_tokens",
                new=AsyncMock(return_value=SimpleNamespace(platform_user_id="UC123")),
            ) as get_account,
            patch(
                "app.routes.ingestion.run_post_ingestion",
                new=AsyncMock(
                    return_value=IngestionResult(
                        success=True,
                        items_fetched=2,
                        items_saved=2,
                        api_calls_made=1,
                        quota_units_used=100,
                    )
                ),
            ) as run_post,
        ):
            response = await self.client.post(
                "/ingestion/posts",
                json={"source_id": str(source_id), "max_videos": 2},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertIn("Ingested 2 videos", body["message"])
        get_account.assert_awaited_once_with(source_id, USER_ID)
        run_post.assert_awaited_once()
        config = run_post.await_args.args[0]
        self.assertEqual(config.source_id, source_id)
        self.assertEqual(config.channel_id, "UC123")
        self.assertEqual(config.max_videos, 2)

    async def test_analytics_returns_topics_sentiment_and_trend(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        with (
            patch(
                "app.routes.workspaces.get_topics_for_workspace",
                new=AsyncMock(return_value=[{"name": "pricing", "share": 60.0, "mentions": 12}]),
            ) as get_topics,
            patch(
                "app.routes.workspaces.get_sentiment_counts",
                new=AsyncMock(return_value={"positive": 6, "neutral": 3, "negative": 1, "total": 10}),
            ) as get_sentiment,
            patch(
                "app.routes.workspaces.get_analytics_weekly_trend",
                new=AsyncMock(return_value=[{"label": "Mon", "value": 40.0}]),
            ) as get_trend,
            patch(
                "app.routes.workspaces._get_analytics_overview",
                new=AsyncMock(
                    return_value=AnalyticsOverview(
                        total_comments=10,
                        analyzed_comments=10,
                        pending_comments=0,
                        analysis_coverage_pct=100.0,
                        positive_count=6,
                        neutral_count=3,
                        negative_count=1,
                        average_sentiment_score=0.4,
                        spam_count=0,
                        spam_pct=0.0,
                        unique_commenters=9,
                        active_sources=1,
                        total_sources=1,
                        active_alerts=0,
                        aspects_scored=1,
                    )
                ),
            ) as get_overview,
            patch(
                "app.routes.workspaces._get_source_analytics",
                new=AsyncMock(return_value=[]),
            ) as get_source_analytics,
            patch(
                "app.routes.workspaces._get_aspect_analytics",
                new=AsyncMock(return_value=[]),
            ) as get_aspect_analytics,
        ):
            response = await self.client.get(
                f"/workspaces/{workspace_id}/analytics",
                params={"window": "30d", "platform": "youtube"},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["topics"][0]["name"], "pricing")
        self.assertEqual(body["sentiment_breakdown"][0]["label"], "Positive")
        self.assertEqual(body["sentiment_breakdown"][0]["value"], 60.0)
        self.assertEqual(body["trend"][0], {"label": "Mon", "value": 40.0})
        get_topics.assert_awaited_once_with(workspace_id, window="30d", platform="youtube")
        get_sentiment.assert_awaited_once_with(workspace_id, window="30d", platform="youtube")
        get_trend.assert_awaited_once_with(workspace_id, window="30d", platform="youtube")
        get_overview.assert_awaited_once_with(workspace_id, "30d", "youtube")
        get_source_analytics.assert_awaited_once_with(workspace_id, "30d", "youtube")
        get_aspect_analytics.assert_awaited_once_with(workspace_id, "youtube")

    async def test_dashboard_counts_unresolved_alerts_as_active(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        with (
            patch("app.routes.workspaces.get_total_mentions", new=AsyncMock(return_value=20)),
            patch(
                "app.routes.workspaces.get_sentiment_breakdown",
                new=AsyncMock(return_value={"positive": 5, "neutral": 10, "negative": 5, "total": 20}),
            ),
            patch("app.routes.workspaces.count_active_alerts", new=AsyncMock(return_value=2)) as count_alerts,
            patch("app.routes.workspaces.get_unique_commenters", new=AsyncMock(return_value=10)),
            patch("app.routes.workspaces.get_weekly_trend", new=AsyncMock(return_value=[10, 20, 30, 40, 50, 60, 70])),
        ):
            response = await self.client.get(f"/workspaces/{workspace_id}/dashboard")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["alerts"], 2)
        self.assertEqual(body["sentiment"], 25.0)
        self.assertEqual(body["engagement"], 50.0)
        count_alerts.assert_awaited_once_with(workspace_id)

    async def test_comments_endpoint_returns_filtered_page_contract(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        comment_id = uuid4()
        now = datetime.now(timezone.utc)
        row = {
            "id": comment_id,
            "author": "Customer One",
            "author_channel_id": "UC_AUTHOR",
            "platform": "youtube",
            "text": "Pricing is too high",
            "sentiment": "negative",
            "sentiment_confidence": 0.82,
            "topics": ["pricing"],
            "spam_score": 0.02,
            "detected_language": "en",
            "created_at": now,
            "like_count": 3,
            "reply_count": 0,
            "is_reply": False,
            "aspect_scores": [
                {
                    "aspect_id": uuid4(),
                    "aspect_name": "pricing",
                    "sentiment": "negative",
                    "confidence": 0.91,
                    "score": -0.91,
                    "relevant_span": "Pricing is too high",
                }
            ],
        }

        with (
            patch("app.routes.workspaces.fetchrow", new=AsyncMock(return_value={"total": 1})) as fetchrow,
            patch("app.routes.workspaces.fetch", new=AsyncMock(return_value=[row])) as fetch,
        ):
            response = await self.client.get(
                f"/workspaces/{workspace_id}/comments",
                params={
                    "page": 1,
                    "limit": 20,
                    "sentiment": "negative",
                    "spam": "clean",
                    "keyword": "pricing",
                },
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["total_pages"], 1)
        self.assertEqual(body["data"][0]["id"], str(comment_id))
        self.assertEqual(body["data"][0]["topics"], ["pricing"])
        self.assertEqual(body["data"][0]["aspect_scores"][0]["aspect_name"], "pricing")
        self.assertEqual(body["data"][0]["aspect_scores"][0]["sentiment"], "negative")
        fetchrow.assert_awaited_once()
        fetch.assert_awaited_once()

    async def test_comments_can_be_filtered_by_source(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        source_id = uuid4()

        with (
            patch("app.routes.workspaces.fetchrow", new=AsyncMock(return_value={"total": 0})) as fetchrow,
            patch("app.routes.workspaces.fetch", new=AsyncMock(return_value=[])) as fetch,
        ):
            response = await self.client.get(
                f"/workspaces/{workspace_id}/comments",
                params={"source_id": str(source_id)},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(str(source_id), str(fetchrow.await_args.args))
        self.assertIn(str(source_id), str(fetch.await_args.args))

    async def test_alerts_can_be_acknowledged_and_resolved(self) -> None:
        app.dependency_overrides[get_current_user_id] = authenticated_user
        app.dependency_overrides[_get_workspace_role] = owner_role

        workspace_id = uuid4()
        alert_id = uuid4()
        now = datetime.now(timezone.utc)
        existing = {
            "id": alert_id,
            "workspace_id": workspace_id,
            "title": "Negative sentiment spike",
        }
        acknowledged = {
            **existing,
            "message": "Negative comments increased.",
            "detail": "Inspect recent comments.",
            "severity": "high",
            "status": "acknowledged",
            "source": "Demo Channel",
            "created_at": now,
            "acknowledged_at": now,
        }
        resolved = {**acknowledged, "status": "resolved"}

        with (
            patch("app.routes.workspaces.get_alert_by_id", new=AsyncMock(return_value=existing)),
            patch("app.routes.workspaces.acknowledge_alert", new=AsyncMock(return_value=acknowledged)),
        ):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/alerts/{alert_id}/acknowledge",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "acknowledged")
        self.assertEqual(response.json()["source"], "Demo Channel")

        with (
            patch("app.routes.workspaces.get_alert_by_id", new=AsyncMock(return_value=existing)),
            patch("app.routes.workspaces.resolve_alert", new=AsyncMock(return_value=resolved)),
        ):
            response = await self.client.post(
                f"/workspaces/{workspace_id}/alerts/{alert_id}/resolve",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "resolved")


class AnalyticsRepositoryTests(unittest.IsolatedAsyncioTestCase):
    def test_topic_keyword_normalisation_removes_noise_and_merges_aliases(self) -> None:
        topics = normalise_topic_keywords(
            ["the", "video", "Price", "prices", "customer service", "quality"],
            limit=5,
        )

        self.assertEqual(topics, ["pricing", "support", "quality"])

    def test_text_topic_fallback_extracts_domain_topics(self) -> None:
        topics = extract_topic_candidates_from_text(
            "The price is too expensive, but the support team helped with delivery.",
            limit=5,
        )

        self.assertEqual(topics[0], "pricing")
        self.assertEqual(set(topics[1:3]), {"support", "delivery"})

    async def test_topics_do_not_fall_back_to_sentiment_labels(self) -> None:
        workspace_id = uuid4()

        with patch(
            "app.services.analytics_repository.fetch",
            new=AsyncMock(side_effect=[[], [], []]),
        ) as fetch:
            topics = await get_topics_for_workspace(workspace_id)

        self.assertEqual(topics, [])
        self.assertEqual(fetch.await_count, 3)

    async def test_topics_fall_back_to_extracted_comment_topics(self) -> None:
        workspace_id = uuid4()

        with patch(
            "app.services.analytics_repository.fetch",
            new=AsyncMock(
                side_effect=[
                    [],
                    [
                        {"name": "pricing", "total_mentions": 3},
                        {"name": "support", "total_mentions": 1},
                    ],
                ]
            ),
        ):
            topics = await get_topics_for_workspace(workspace_id)

        self.assertEqual(
            topics,
            [
                {"name": "pricing", "share": 75.0, "mentions": 3},
                {"name": "support", "share": 25.0, "mentions": 1},
            ],
        )

    async def test_topics_fall_back_to_raw_comment_text_when_topics_are_missing(self) -> None:
        workspace_id = uuid4()

        with patch(
            "app.services.analytics_repository.fetch",
            new=AsyncMock(
                side_effect=[
                    [],
                    [],
                    [
                        {"text": "The pricing is too expensive for this quality"},
                        {"text": "Support helped with delivery"},
                        {"text": "Shipping and delivery are slow"},
                    ],
                ]
            ),
        ):
            topics = await get_topics_for_workspace(workspace_id)

        self.assertEqual(
            topics[:4],
            [
                {"name": "delivery", "share": 28.6, "mentions": 2},
                {"name": "pricing", "share": 14.3, "mentions": 1},
                {"name": "quality", "share": 14.3, "mentions": 1},
                {"name": "support", "share": 14.3, "mentions": 1},
            ],
        )

    async def test_topic_rows_are_cleaned_and_merged_before_display(self) -> None:
        workspace_id = uuid4()

        with patch(
            "app.services.analytics_repository.fetch",
            new=AsyncMock(
                return_value=[
                    {"name": "the", "total_mentions": 9},
                    {"name": "price", "total_mentions": 3},
                    {"name": "cost", "total_mentions": 2},
                    {"name": "support", "total_mentions": 1},
                ]
            ),
        ):
            topics = await get_topics_for_workspace(workspace_id)

        self.assertEqual(
            topics,
            [
                {"name": "pricing", "share": 83.3, "mentions": 5},
                {"name": "support", "share": 16.7, "mentions": 1},
            ],
        )


class AnalysisWorkerRollupTests(unittest.IsolatedAsyncioTestCase):
    async def test_worker_run_claiming_returns_queued_run_metadata(self) -> None:
        run_id = uuid4()
        workspace_id = uuid4()

        with patch(
            "app.workers.analysis_worker.fetchrow",
            new=AsyncMock(return_value={"id": run_id, "workspace_id": workspace_id, "workspace_name": "AK47"}),
        ) as fetchrow:
            claimed = await _claim_worker_run(run_id)

        self.assertEqual(claimed["id"], run_id)
        self.assertEqual(claimed["workspace_id"], workspace_id)
        self.assertIn("status = 'queued'", fetchrow.await_args.args[0])

    async def test_next_queued_run_claim_uses_skip_locked(self) -> None:
        run_id = uuid4()

        with patch(
            "app.workers.analysis_worker.fetchrow",
            new=AsyncMock(return_value={"id": run_id, "workspace_id": None, "workspace_name": None}),
        ) as fetchrow:
            claimed = await _claim_next_queued_run()

        self.assertEqual(claimed["id"], run_id)
        self.assertIn("FOR UPDATE SKIP LOCKED", fetchrow.await_args.args[0])

    def test_aspect_score_maps_sentiment_to_signed_confidence(self) -> None:
        self.assertEqual(_aspect_score("positive", 0.8), 0.8)
        self.assertEqual(_aspect_score("negative", 0.7), -0.7)
        self.assertEqual(_aspect_score("neutral", 0.9), 0.0)
        self.assertEqual(_aspect_score(None, None), 0.0)

    async def test_upsert_comment_aspect_scores_persists_each_aspect(self) -> None:
        comment_id = uuid4()
        workspace_id = uuid4()
        result = {
            "sentiment": {
                "aspects": [
                    {"aspect": "pricing", "sentiment": "negative", "confidence": 0.75},
                    {"aspect": "support", "sentiment": "positive", "confidence": 0.6},
                ],
            },
        }

        with patch("app.workers.analysis_worker.execute", new=AsyncMock()) as execute:
            await _upsert_comment_aspect_scores(comment_id, workspace_id, result)

        self.assertEqual(execute.await_count, 3)
        cleanup_args = execute.await_args_list[0].args
        self.assertEqual(cleanup_args[1], comment_id)
        self.assertEqual(cleanup_args[2], workspace_id)
        self.assertEqual(cleanup_args[3], ["pricing", "support"])

        first_insert_args = execute.await_args_list[1].args
        self.assertEqual(first_insert_args[1], comment_id)
        self.assertEqual(first_insert_args[2], workspace_id)
        self.assertEqual(first_insert_args[3], "pricing")
        self.assertEqual(first_insert_args[4], -0.75)
        self.assertEqual(first_insert_args[5], "negative")
        self.assertEqual(first_insert_args[6], 0.75)

    async def test_generate_source_alerts_creates_threshold_alerts(self) -> None:
        source_id = uuid4()
        workspace_id = uuid4()

        with (
            patch(
                "app.workers.analysis_worker.fetchrow",
                new=AsyncMock(
                    return_value={
                        "workspace_id": workspace_id,
                        "source_name": "Demo Channel",
                        "total": 20,
                        "negative_count": 10,
                        "avg_sentiment": -0.42,
                        "spam_count": 6,
                    }
                ),
            ),
            patch(
                "app.workers.analysis_worker.create_alert_if_not_open",
                new=AsyncMock(),
            ) as create_alert,
            patch(
                "app.workers.analysis_worker.resolve_open_alerts_for_condition",
                new=AsyncMock(),
            ),
        ):
            await _generate_source_alerts({source_id})

        self.assertEqual(create_alert.await_count, 3)
        titles = {call.kwargs["title"] for call in create_alert.await_args_list}
        self.assertEqual(
            titles,
            {
                "Negative sentiment spike",
                "Low average sentiment",
                "Spam activity spike",
            },
        )

    async def test_generate_source_alerts_ignores_small_samples(self) -> None:
        source_id = uuid4()
        workspace_id = uuid4()

        with (
            patch(
                "app.workers.analysis_worker.fetchrow",
                new=AsyncMock(
                    return_value={
                        "workspace_id": workspace_id,
                        "source_name": "Demo Channel",
                        "total": 5,
                        "negative_count": 5,
                        "avg_sentiment": -0.9,
                        "spam_count": 5,
                    }
                ),
            ),
            patch(
                "app.workers.analysis_worker.create_alert_if_not_open",
                new=AsyncMock(),
            ) as create_alert,
            patch(
                "app.workers.analysis_worker.resolve_open_alerts_for_condition",
                new=AsyncMock(),
            ),
        ):
            await _generate_source_alerts({source_id})

        create_alert.assert_not_awaited()

    async def test_generate_source_alerts_uses_workspace_thresholds(self) -> None:
        source_id = uuid4()
        workspace_id = uuid4()

        with (
            patch(
                "app.workers.analysis_worker.fetchrow",
                new=AsyncMock(
                    return_value={
                        "workspace_id": workspace_id,
                        "source_name": "Demo Channel",
                        "total": 20,
                        "negative_count": 8,
                        "avg_sentiment": -0.32,
                        "spam_count": 4,
                        "negative_sentiment_pct": 45.0,
                        "low_average_sentiment_score": -0.3,
                        "spam_pct_threshold": 30.0,
                        "min_comments": 10,
                    }
                ),
            ),
            patch(
                "app.workers.analysis_worker.create_alert_if_not_open",
                new=AsyncMock(),
            ) as create_alert,
            patch(
                "app.workers.analysis_worker.resolve_open_alerts_for_condition",
                new=AsyncMock(),
            ) as resolve_alerts,
        ):
            await _generate_source_alerts({source_id})

        self.assertEqual(create_alert.await_count, 1)
        self.assertEqual(create_alert.await_args.kwargs["title"], "Low average sentiment")
        resolved_titles = {call.kwargs["title"] for call in resolve_alerts.await_args_list}
        self.assertEqual(resolved_titles, {"Negative sentiment spike", "Spam activity spike"})

    async def test_generate_source_alerts_accepts_zero_thresholds(self) -> None:
        source_id = uuid4()
        workspace_id = uuid4()

        with (
            patch(
                "app.workers.analysis_worker.fetchrow",
                new=AsyncMock(
                    return_value={
                        "workspace_id": workspace_id,
                        "source_name": "Demo Channel",
                        "total": 20,
                        "negative_count": 1,
                        "avg_sentiment": 0.2,
                        "spam_count": 0,
                        "negative_sentiment_pct": Decimal("0.00"),
                        "low_average_sentiment_score": Decimal("-0.35"),
                        "spam_pct_threshold": Decimal("25.00"),
                        "min_comments": 10,
                    }
                ),
            ),
            patch(
                "app.workers.analysis_worker.create_alert_if_not_open",
                new=AsyncMock(),
            ) as create_alert,
            patch(
                "app.workers.analysis_worker.resolve_open_alerts_for_condition",
                new=AsyncMock(),
            ),
        ):
            await _generate_source_alerts({source_id})

        create_alert.assert_awaited_once()
        self.assertEqual(create_alert.await_args.kwargs["title"], "Negative sentiment spike")

    async def test_generate_source_alerts_resolves_when_threshold_no_longer_matches(self) -> None:
        source_id = uuid4()
        workspace_id = uuid4()

        with (
            patch(
                "app.workers.analysis_worker.fetchrow",
                new=AsyncMock(
                    return_value={
                        "workspace_id": workspace_id,
                        "source_name": "Demo Channel",
                        "total": 20,
                        "negative_count": 2,
                        "avg_sentiment": 0.2,
                        "spam_count": 0,
                        "negative_sentiment_pct": Decimal("50.00"),
                        "low_average_sentiment_score": Decimal("-0.35"),
                        "spam_pct_threshold": Decimal("25.00"),
                        "min_comments": 10,
                    }
                ),
            ),
            patch(
                "app.workers.analysis_worker.create_alert_if_not_open",
                new=AsyncMock(),
            ) as create_alert,
            patch(
                "app.workers.analysis_worker.resolve_open_alerts_for_condition",
                new=AsyncMock(),
            ) as resolve_alerts,
        ):
            await _generate_source_alerts({source_id})

        create_alert.assert_not_awaited()
        resolved_titles = {call.kwargs["title"] for call in resolve_alerts.await_args_list}
        self.assertEqual(
            resolved_titles,
            {"Negative sentiment spike", "Low average sentiment", "Spam activity spike"},
        )

    async def test_refresh_aspect_summaries_runs_for_each_changed_source(self) -> None:
        source_a = uuid4()
        source_b = uuid4()

        with patch("app.workers.analysis_worker.execute", new=AsyncMock()) as execute:
            await _refresh_aspect_summaries({source_a, source_b})

        self.assertEqual(execute.await_count, 2)
        called_sources = {call.args[1] for call in execute.await_args_list}
        self.assertEqual(called_sources, {source_a, source_b})


if __name__ == "__main__":
    unittest.main()
