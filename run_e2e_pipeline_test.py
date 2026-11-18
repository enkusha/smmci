#!/usr/bin/env python3
"""
test_e2e_pipeline.py
End-to-end test for the YouTube ingestion + multimodal analysis pipeline.

Usage:
    python run_pipeline_test.py

Prerequisites:
    - Database must be migrated (python -m app.db.migrate)
    - .env must have a valid YOUTUBE_API_KEY (public data) or
      a connected social account with OAuth tokens (private data)
    - Server should be running on PORT=8001

This script:
  1. Creates a test user + workspace + source (YouTube channel)
  2. Triggers post ingestion (fetches latest videos from the channel)
  3. Triggers comment ingestion for the first video
  4. Triggers multimodal analysis (NLP + vision thumbnail analysis)
  5. Prints results at each step
"""
import asyncio
import sys
from uuid import uuid4

from app.config import settings
from app.db.pool import fetch, fetchrow, execute, init_pool, close_pool


# ── Test data ──────────────────────────────────────────────────────────────────

TEST_CHANNEL_ID = "UC_x5XG1OV2P6uZZ5FSM9Ttw"  # Python channel (public test channel)
TEST_CHANNEL_URL = "https://www.youtube.com/@PyMotionOfficial"
TEST_CHANNEL_NAME = "PyMotion Official"


# ── Setup helpers ──────────────────────────────────────────────────────────────

async def setup_test_user() -> tuple[str, str]:
    """Create or get test user. Returns (user_id, email)."""
    email = "test_e2e@brandintel.dev"
    existing = await fetchrow(
        "SELECT id, email FROM users WHERE email = $1", email
    )
    if existing:
        print(f"  Using existing user: {existing['id']} ({email})")
        return str(existing["id"]), email

    user_id = str(uuid4())
    await execute(
        """
        INSERT INTO users (id, email, is_verified)
        VALUES ($1, $2, TRUE)
        ON CONFLICT (email) DO NOTHING
        """,
        user_id, email,
    )
    print(f"  Created test user: {user_id} ({email})")
    return user_id, email


async def setup_test_workspace(owner_id: str) -> str:
    """Create or get test workspace. Returns workspace_id."""
    name = "E2E Test Workspace"
    existing = await fetchrow(
        "SELECT id FROM workspaces WHERE owner_id = $1 AND name = $2", owner_id, name
    )
    if existing:
        print(f"  Using existing workspace: {existing['id']}")
        return str(existing["id"])

    workspace_id = str(uuid4())
    await execute(
        """
        INSERT INTO workspaces (id, owner_id, name, description)
        VALUES ($1, $2, $3, 'E2E test workspace - safe to delete')
        """,
        workspace_id, owner_id, name,
    )

    # Add owner as member
    await execute(
        """
        INSERT INTO workspace_members (workspace_id, user_id, role)
        VALUES ($1, $2, 'owner')
        ON CONFLICT DO NOTHING
        """,
        workspace_id, owner_id,
    )
    print(f"  Created workspace: {workspace_id}")
    return workspace_id


async def setup_test_source(workspace_id: str, added_by: str) -> tuple[str, str]:
    """Create or get YouTube source. Returns (source_id, platform_channel_id)."""
    existing = await fetchrow(
        """
        SELECT id, platform_channel_id FROM sources
        WHERE workspace_id = $1 AND platform_channel_id = $2
        """,
        workspace_id, TEST_CHANNEL_ID,
    )
    if existing:
        print(f"  Using existing source: {existing['id']}")
        return str(existing["id"]), existing["platform_channel_id"]

    source_id = str(uuid4())
    await execute(
        """
        INSERT INTO sources (
            id, workspace_id, added_by, platform, platform_channel_id,
            channel_url, channel_name, status,
            ingest_interval_hours, max_videos_per_run, max_comments_per_video
        ) VALUES ($1,$2,$3,'youtube',$4,$5,$6,'active',24,5,20)
        """,
        source_id, workspace_id, added_by,
        TEST_CHANNEL_ID, TEST_CHANNEL_URL, TEST_CHANNEL_NAME,
    )
    print(f"  Created source: {source_id} (channel: {TEST_CHANNEL_ID})")
    return source_id, TEST_CHANNEL_ID


async def setup_social_account(user_id: str, channel_id: str) -> str:
    """Create or get social account. Returns social_account_id."""
    existing = await fetchrow(
        """
        SELECT id FROM social_accounts
        WHERE user_id = $1 AND platform_user_id = $2 AND platform = 'youtube'
        """,
        user_id, channel_id,
    )
    if existing:
        print(f"  Using existing social account: {existing['id']}")
        return str(existing["id"])

    acct_id = str(uuid4())
    await execute(
        """
        INSERT INTO social_accounts (
            id, user_id, platform, platform_user_id, platform_username,
            access_token, refresh_token, expires_at, is_active
        ) VALUES ($1,$2,'youtube',$3,$4,'test-access-token','test-refresh-token',
                  NOW() + INTERVAL '1 hour', TRUE)
        """,
        acct_id, user_id, channel_id, "TestChannel",
    )
    print(f"  Created social account: {acct_id}")
    return acct_id


async def setup_analysis_job(source_id: str, user_id: str, social_account_id: str) -> str:
    """Create analysis job. Returns job_id."""
    job_id = str(uuid4())
    await execute(
        """
        INSERT INTO analysis_jobs (id, source_id, user_id, social_account_id,
                                   target_type, target_id, target_title, status, created_at)
        VALUES ($1, $2, $3, $4, 'channel', $5, 'E2E Test Channel', 'pending', NOW())
        ON CONFLICT DO NOTHING
        """,
        job_id, source_id, user_id, social_account_id, TEST_CHANNEL_ID,
    )
    print(f"  Created analysis job: {job_id}")
    return job_id


# ── Pipeline runners ───────────────────────────────────────────────────────────

async def run_post_ingestion_test(source_id: str, channel_id: str, user_id: str):
    """Test post ingestion pipeline."""
    from app.ingestion.post_pipeline import run_post_ingestion
    from app.models.ingestion_models import VideoIngestionConfig

    print("\n[Step 2] Running post ingestion...")
    config = VideoIngestionConfig(
        source_id=source_id,
        channel_id=channel_id,
        max_videos=3,
        max_videos_total=None,
        fetch_stats=True,
    )
    result = await run_post_ingestion(config, user_id)

    print(f"  ✓ Post ingestion done — fetched={result.items_fetched}, "
          f"saved={result.items_saved}, quota={result.quota_units_used}")
    if not result.success:
        print(f"  ✗ Failed: {result.error_code} — {result.error_message}")
    return result


async def run_comment_ingestion_test(source_id: str, job_id: str, user_id: str):
    """Test comment ingestion on the most recent post."""
    from app.ingestion.comment_pipeline import run_comment_ingestion
    from app.models.ingestion_models import CommentIngestionConfig

    # Get the most recent post for this source
    post = await fetchrow(
        """
        SELECT id, platform_post_id FROM posts
        WHERE source_id = $1
        ORDER BY published_at DESC
        LIMIT 1
        """,
        source_id,
    )
    if not post:
        print("  ✗ No posts found — skipping comment ingestion")
        return None

    video_id = post["platform_post_id"]
    post_id = post["id"]
    print(f"\n[Step 3] Running comment ingestion on video: {video_id}")

    config = CommentIngestionConfig(
        source_id=source_id,
        job_id=job_id,
        video_id=video_id,
        max_comments=5,
        language_filter=None,
    )
    result = await run_comment_ingestion(config, user_id, post_id=post_id)

    print(f"  ✓ Comment ingestion done — fetched={result.items_fetched}, "
          f"saved={result.items_saved}, quota={result.quota_units_used}")
    if not result.success:
        print(f"  ✗ Failed: {result.error_code} — {result.error_message}")
    return result


async def run_multimodal_analysis_test(job_id: str, source_id: str):
    """Test multimodal analysis pipeline."""
    print("\n[Step 4] Running multimodal analysis...")
    try:
        from app.ingestion.multimodal_analysis_pipeline import run_multimodal_analysis
    except (ImportError, ValueError) as exc:
        print(f"  ⚠ Multimodal analysis unavailable (dependency issue): {exc}")
        print("  This is a dependency setup issue — install tf-keras if you need this.")
        return None

    result = await run_multimodal_analysis(job_id=job_id, source_id=source_id)

    print(f"  ✓ Multimodal analysis done — total_analyzed={result.total_analyzed}")
    print(f"    Comments: analyzed={result.comments.comments_analyzed}, "
          f"updated={result.comments.comments_updated}, "
          f"errors={len(result.comments.errors)}")
    print(f"    Thumbnails: analyzed={result.thumbnails.posts_analyzed}, "
          f"updated={result.thumbnails.posts_updated}, "
          f"errors={len(result.thumbnails.errors)}")
    if result.comments.errors:
        for err in result.comments.errors[:3]:
            print(f"      - {err}")
    if result.thumbnails.errors:
        for err in result.thumbnails.errors[:3]:
            print(f"      - {err}")
    return result


# ── Query helpers ──────────────────────────────────────────────────────────────

async def show_recent_posts(source_id: str):
    posts = await fetch(
        """
        SELECT id, platform_post_id, title, published_at,
               comment_count, view_count
        FROM posts
        WHERE source_id = $1
        ORDER BY published_at DESC
        LIMIT 5
        """,
        source_id,
    )
    print(f"\n  Posts in DB: {len(posts)}")
    for p in posts:
        print(f"    [{p['platform_post_id']}] {p['title'][:60]} "
              f"| views={p.get('view_count','?')} | comments={p.get('comment_count','?')}")


async def show_recent_comments(job_id: str):
    comments = await fetch(
        """
        SELECT id, text_original, sentiment_label, detected_language,
               text_sentiment_score
        FROM youtube_comments
        WHERE job_id = $1
        ORDER BY published_at DESC
        LIMIT 5
        """,
        job_id,
    )
    print(f"\n  Comments in DB: {len(comments)}")
    for c in comments:
        text = (c['text_original'] or '')[:50]
        print(f"    [{c['sentiment_label'] or 'N/A':8}] {text!r} | "
              f"lang={c['detected_language']} score={c.get('text_sentiment_score')}")


# ── Main ───────────────────────────────────────────────────────────────────────

async def main():
    print("=" * 60)
    print("E2E Pipeline Test")
    print("=" * 60)

    print("\n[Step 1] Setting up test data...")
    await init_pool()
    user_id, email = await setup_test_user()
    workspace_id = await setup_test_workspace(user_id)
    source_id, channel_id = await setup_test_source(workspace_id, user_id)
    social_account_id = await setup_social_account(user_id, channel_id)
    job_id = await setup_analysis_job(source_id, user_id, social_account_id)

    print("\n" + "=" * 60)
    print("Pipeline results")
    print("=" * 60)

    # Step 2: Post ingestion
    post_result = await run_post_ingestion_test(source_id, channel_id, user_id)
    await show_recent_posts(source_id)

    # Step 3: Comment ingestion
    comment_result = await run_comment_ingestion_test(source_id, job_id, user_id)
    if comment_result and comment_result.items_saved > 0:
        await show_recent_comments(job_id)

    # Step 4: Multimodal analysis
    await run_multimodal_analysis_test(job_id, source_id)

    print("\n" + "=" * 60)
    print("E2E test complete.")
    print("Check /docs → /ingestion/* for HTTP API alternatives.")
    print("=" * 60)
    await close_pool()


if __name__ == "__main__":
    if settings.youtube_api_key in ("", "your_youtube_api_key_here"):
        print("WARNING: YOUTUBE_API_KEY is not set or is placeholder.")
        print("Post ingestion will fail. Set a valid key in .env to test.\n")

    asyncio.run(main())