-- Migration: 004_workspaces_sources_aspects.sql
-- Workspaces, sources (public channel URLs), aspects (ABSA), and analysis results.
-- Replaces the social_account_id-scoped ingestion model with a source-scoped one.
-- Run AFTER 003_create_ingestion_tables.sql

-- ─────────────────────────────────────────────────────────────────────────────
-- WORKSPACES
-- A workspace is a named analysis project owned by a user.
-- Multiple users can be members of the same workspace.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS workspaces (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id      UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name          VARCHAR(255) NOT NULL,
  description   TEXT,
  is_active     BOOLEAN NOT NULL DEFAULT TRUE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workspaces_owner ON workspaces(owner_id);

CREATE TRIGGER update_workspaces_updated_at
  BEFORE UPDATE ON workspaces
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ─────────────────────────────────────────────────────────────────────────────
-- WORKSPACE MEMBERS
-- Many-to-many: users <-> workspaces with roles
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TYPE workspace_role AS ENUM ('owner', 'editor', 'viewer');

CREATE TABLE IF NOT EXISTS workspace_members (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id   UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role           workspace_role NOT NULL DEFAULT 'viewer',
  invited_by     UUID REFERENCES users(id) ON DELETE SET NULL,
  joined_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  UNIQUE (workspace_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_ws_members_workspace ON workspace_members(workspace_id);
CREATE INDEX IF NOT EXISTS idx_ws_members_user      ON workspace_members(user_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- SOURCES
-- A source is a public channel URL a user adds to a workspace.
-- Decoupled from social_accounts — no OAuth needed for public data.
-- One source row represents one channel across ALL platforms (youtube/ig/fb).
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TYPE source_platform AS ENUM ('youtube', 'instagram', 'facebook');
CREATE TYPE source_status   AS ENUM ('active', 'paused', 'error', 'pending_validation');

CREATE TABLE IF NOT EXISTS sources (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id        UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  added_by            UUID NOT NULL REFERENCES users(id) ON DELETE SET NULL,

  platform            source_platform NOT NULL DEFAULT 'youtube',
  platform_channel_id VARCHAR(255),          -- Resolved channel ID (e.g. UC...)
  channel_url         TEXT NOT NULL,         -- Raw URL the user pasted
  channel_name        TEXT,                  -- Resolved display name
  channel_thumbnail   TEXT,                  -- Resolved avatar

  status              source_status NOT NULL DEFAULT 'pending_validation',
  status_reason       TEXT,                  -- e.g. "channel not found"

  -- Ingestion schedule: how often to pull new posts + comments
  ingest_interval_hours INT NOT NULL DEFAULT 24,
  last_ingested_at    TIMESTAMPTZ,
  next_ingest_at      TIMESTAMPTZ,

  -- Per-source ingestion limits
  max_videos_per_run  INT NOT NULL DEFAULT 50,
  max_comments_per_video INT NOT NULL DEFAULT 500,

  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  -- A channel can only be added once per workspace
  UNIQUE (workspace_id, platform, platform_channel_id)
);

CREATE INDEX IF NOT EXISTS idx_sources_workspace   ON sources(workspace_id);
CREATE INDEX IF NOT EXISTS idx_sources_next_ingest ON sources(next_ingest_at)
  WHERE status = 'active' AND next_ingest_at IS NOT NULL;

CREATE TRIGGER update_sources_updated_at
  BEFORE UPDATE ON sources
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ─────────────────────────────────────────────────────────────────────────────
-- POSTS  (re-scoped: source_id replaces social_account_id)
-- Drop the old constraint from migration 003 if it exists and re-create.
-- ─────────────────────────────────────────────────────────────────────────────
-- Add source_id column to existing posts table
DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name='posts' AND column_name='source_id'
  ) THEN
    ALTER TABLE posts ADD COLUMN source_id UUID REFERENCES sources(id) ON DELETE CASCADE;
  END IF;
END $$;

-- New posts should use source_id; keep social_account_id nullable for backward compat
ALTER TABLE posts ALTER COLUMN social_account_id DROP NOT NULL;

CREATE INDEX IF NOT EXISTS idx_posts_source_id ON posts(source_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- INGESTION CURSORS  (re-scoped to source_id)
-- ─────────────────────────────────────────────────────────────────────────────
DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name='ingestion_cursors' AND column_name='source_id'
  ) THEN
    ALTER TABLE ingestion_cursors ADD COLUMN source_id UUID REFERENCES sources(id) ON DELETE CASCADE;
  END IF;
END $$;

ALTER TABLE ingestion_cursors ALTER COLUMN social_account_id DROP NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_cursors_source_type_target
  ON ingestion_cursors(source_id, cursor_type, target_id)
  WHERE source_id IS NOT NULL;

-- ─────────────────────────────────────────────────────────────────────────────
-- INGESTION JOB LOG  (add source_id)
-- ─────────────────────────────────────────────────────────────────────────────
DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name='ingestion_job_log' AND column_name='source_id'
  ) THEN
    ALTER TABLE ingestion_job_log ADD COLUMN source_id UUID REFERENCES sources(id) ON DELETE CASCADE;
  END IF;
END $$;

ALTER TABLE ingestion_job_log ALTER COLUMN social_account_id DROP NOT NULL;

CREATE INDEX IF NOT EXISTS idx_ingest_log_source ON ingestion_job_log(source_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- ASPECTS
-- Free-text ABSA aspects per workspace (e.g. "battery life", "customer service").
-- Analysis scores each comment against all active aspects in the workspace.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS aspects (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id  UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  name          VARCHAR(255) NOT NULL,          -- e.g. "battery life"
  description   TEXT,                           -- optional clarification for the NLP model
  is_active     BOOLEAN NOT NULL DEFAULT TRUE,
  created_by    UUID REFERENCES users(id) ON DELETE SET NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  UNIQUE (workspace_id, name)
);

CREATE INDEX IF NOT EXISTS idx_aspects_workspace ON aspects(workspace_id);

CREATE TRIGGER update_aspects_updated_at
  BEFORE UPDATE ON aspects
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ─────────────────────────────────────────────────────────────────────────────
-- COMMENT ASPECT SCORES
-- One row per (comment, aspect) pair — the output of ABSA.
-- sentiment_score: -1.0 (very negative) to 1.0 (very positive)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS comment_aspect_scores (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  comment_id      UUID NOT NULL REFERENCES youtube_comments(id) ON DELETE CASCADE,
  aspect_id       UUID NOT NULL REFERENCES aspects(id) ON DELETE CASCADE,

  sentiment_score   NUMERIC(5,4) NOT NULL,   -- -1.0000 to 1.0000
  sentiment_label   VARCHAR(20)  NOT NULL,   -- 'positive' | 'neutral' | 'negative'
  confidence        NUMERIC(4,3),            -- 0.000 to 1.000
  relevant_span     TEXT,                    -- the excerpt from the comment that matched

  scored_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  UNIQUE (comment_id, aspect_id)
);

CREATE INDEX IF NOT EXISTS idx_cas_comment   ON comment_aspect_scores(comment_id);
CREATE INDEX IF NOT EXISTS idx_cas_aspect    ON comment_aspect_scores(aspect_id);
CREATE INDEX IF NOT EXISTS idx_cas_label     ON comment_aspect_scores(aspect_id, sentiment_label);

-- ─────────────────────────────────────────────────────────────────────────────
-- ASPECT SUMMARY (denormalised rollup per source per aspect)
-- Updated after each ingestion+analysis run for fast dashboard queries.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS aspect_summaries (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id      UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  source_id         UUID NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  aspect_id         UUID NOT NULL REFERENCES aspects(id) ON DELETE CASCADE,

  total_mentions    INT NOT NULL DEFAULT 0,
  positive_count    INT NOT NULL DEFAULT 0,
  neutral_count     INT NOT NULL DEFAULT 0,
  negative_count    INT NOT NULL DEFAULT 0,
  avg_score         NUMERIC(5,4),

  last_computed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  UNIQUE (source_id, aspect_id)
);

CREATE INDEX IF NOT EXISTS idx_aspect_summary_workspace ON aspect_summaries(workspace_id);
CREATE INDEX IF NOT EXISTS idx_aspect_summary_source    ON aspect_summaries(source_id);
CREATE INDEX IF NOT EXISTS idx_aspect_summary_aspect    ON aspect_summaries(aspect_id);