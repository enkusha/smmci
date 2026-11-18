# app/main.py
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.middleware.security import OriginCheckMiddleware, check_session_secret

from app.config import settings
from app.db.pool import close_pool, fetchrow, init_pool
from app.models.schemas import HealthResponse, SystemStatusResponse
from app.routes.auth import router as auth_router
from app.routes.ingestion import router as ingestion_router
from app.routes.workspaces import router as workspace_router
from app.routes.social_accounts import router as social_router
from app.routes.sources import router as sources_router
from app.routes.admin import router as admin_router
from app.scheduler.scheduler import scheduler_status, start_scheduler, stop_scheduler
from app.workers.analysis_worker_manager import analysis_worker_manager

logging.basicConfig(
    level=logging.DEBUG if not settings.is_production else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    check_session_secret()
    logger.info("🚀 Starting up — initialising database pool...")
    await init_pool()
    logger.info("✓ Database pool ready")

    from app.services.auth_repository import promote_configured_admins
    promoted = await promote_configured_admins()
    if promoted:
        logger.info("✓ Platform admin granted from ADMIN_EMAILS: %s", ", ".join(promoted))

    from app.services.session_store import cleanup_sessions
    try:
        await cleanup_sessions()
    except Exception:  # table missing before migration 020 – not fatal
        logger.warning("Session cleanup skipped (run: python -m app.db.migrate)")

    if settings.scheduler_enabled:
        logger.info("⏰ Starting background scheduler...")
        start_scheduler()
        logger.info("✓ Scheduler started")
    else:
        logger.info("⏭ Background scheduler disabled")

    if settings.analysis_auto_run_enabled:
        logger.info("🤖 Starting persistent analysis worker subprocess...")
        await analysis_worker_manager.start()
        logger.info("✓ Analysis worker started")
    else:
        logger.info("⏭ Analysis worker disabled")

    yield

    if settings.analysis_auto_run_enabled:
        logger.info("Shutting down — stopping analysis worker...")
        await analysis_worker_manager.stop()
        logger.info("✓ Analysis worker stopped")

    if settings.scheduler_enabled:
        logger.info("Shutting down — stopping scheduler...")
        stop_scheduler()
        logger.info("✓ Scheduler stopped")

    logger.info("Closing database pool...")
    await close_pool()
    logger.info("✓ Database pool closed")


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="YouTube Sentiment Service",
    description="Verify YouTube accounts, ingest videos + comments, analyse sentiment.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── Middleware ────────────────────────────────────────────────────────────────
# Order: CORS (outermost) -> Origin check -> session cookie -> routes.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret_key,
    session_cookie="session",
    max_age=settings.session_absolute_hours * 60 * 60,
    https_only=settings.is_production,
    same_site="none" if settings.is_production else "lax",
)
app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.allowed_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["*"],
)

# ── Routes ────────────────────────────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(social_router)
app.include_router(ingestion_router)
app.include_router(workspace_router)
app.include_router(sources_router)
app.include_router(admin_router)


@app.get("/health", response_model=HealthResponse, tags=["Meta"])
async def health_check() -> HealthResponse:
    try:
        await fetchrow("SELECT 1")
        db_status = "connected"
    except Exception:
        db_status = "disconnected"

    return HealthResponse(
        status="ok" if db_status == "connected" else "degraded",
        db=db_status,
        timestamp=datetime.now(tz=timezone.utc),
    )


@app.get("/status", response_model=SystemStatusResponse, tags=["Meta"])
async def system_status() -> SystemStatusResponse:
    now = datetime.now(tz=timezone.utc)

    try:
        db_row = await fetchrow("SELECT 1")
        db_status = "connected" if db_row else "disconnected"
    except Exception:
        db_status = "disconnected"

    source_counts = {
        "total": 0,
        "active": 0,
        "pending_validation": 0,
        "error": 0,
        "due": 0,
    }
    ingestion_counts = {
        "posts": 0,
        "comments": 0,
        "comments_last_24h": 0,
    }
    analysis_counts = {
        "processed_comments": 0,
        "pending_comments": 0,
    }

    if db_status == "connected":
        source_row = await fetchrow(
            """
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (WHERE status = 'active') AS active,
                COUNT(*) FILTER (WHERE status = 'pending_validation') AS pending_validation,
                COUNT(*) FILTER (WHERE status = 'error') AS error,
                COUNT(*) FILTER (
                    WHERE status = 'active' AND next_ingest_at <= NOW()
                ) AS due
            FROM sources
            JOIN workspaces ON workspaces.id = sources.workspace_id
            WHERE workspaces.is_active = TRUE
            """
        )
        if source_row:
            source_counts = {key: int(source_row[key] or 0) for key in source_counts}

        ingestion_row = await fetchrow(
            """
            SELECT
                COUNT(DISTINCT p.id) AS posts,
                COUNT(DISTINCT yc.id) AS comments,
                (
                    COUNT(DISTINCT yc.id) FILTER (
                        WHERE yc.created_at >= NOW() - INTERVAL '24 hours'
                    )
                ) AS comments_last_24h
            FROM sources s
            JOIN workspaces w ON w.id = s.workspace_id
            LEFT JOIN analysis_jobs aj ON aj.source_id = s.id
            LEFT JOIN posts p ON p.source_id = aj.source_id
                AND p.platform_post_id = aj.target_id
            LEFT JOIN youtube_comments yc ON yc.job_id = aj.id
            WHERE w.is_active = TRUE
              AND s.status = 'active'
            """
        )
        if ingestion_row:
            ingestion_counts = {
                key: int(ingestion_row[key] or 0) for key in ingestion_counts
            }

        analysis_row = await fetchrow(
            """
            SELECT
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
            JOIN workspaces w ON w.id = s.workspace_id
            WHERE w.is_active = TRUE
              AND s.status = 'active'
            """
        )
        if analysis_row:
            analysis_counts = {
                key: int(analysis_row[key] or 0) for key in analysis_counts
            }

    pending = analysis_counts["pending_comments"]
    status = "ok" if db_status == "connected" and pending == 0 else "degraded"

    return SystemStatusResponse(
        status=status,
        db=db_status,
        scheduler=scheduler_status(),
        sources=source_counts,
        ingestion=ingestion_counts,
        analysis=analysis_counts,
        timestamp=now,
    )
