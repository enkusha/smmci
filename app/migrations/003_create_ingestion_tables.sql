-- Migration: 003_create_ingestion_tables.sql
-- Posts, ingestion state cursors, and job audit log
-- Run AFTER 002_create_sentiment_tables.sql

-- ─────────────────────────────────────────────────────────────────────────────
-- POSTS  (normalised YouTube video / playlist representation)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS posts (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  social_account_id   UUID NOT NULL REFERENCES social_accounts(id) ON DELETE CASCADE,

  -- YouTube identity
  platform            VARCHAR(50)  NOT NULL DEFAULT 'youtube',
  platform_post_id    VARCHAR(255) NOT NULL,          -- YouTube video ID
  post_type           VARCHAR(50)  NOT NULL DEFAULT 'video',  -- 'video' | 'short' | 'live'

  -- Content
  title               TEXT,
  description         TEXT,
  thumbnail_url       TEXT,
  published_at        TIMESTAMPTZ,

  -- Stats (snapshot at last ingest)
  view_count          BIGINT DEFAULT 0,
  like_count          BIGINT DEFAULT 0,
  comment_count       BIGINT DEFAULT 0,

  -- Ingestion state
  comments_ingested   BOOLEAN NOT NULL DEFAULT FALSE,
  last_ingested_at    TIMESTAMPTZ,
  next_ingest_at      TIMESTAMPTZ,     -- scheduler sets this to control re-ingestion cadence

  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  UNIQUE (social_account_id, platform_post_id)
);

CREATE INDEX IF NOT EXISTS idx_posts_account_id   ON posts(social_account_id);
CREATE INDEX IF NOT EXISTS idx_posts_published_at ON posts(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_next_ingest  ON posts(next_ingest_at)
  WHERE next_ingest_at IS NOT NULL;

CREATE TRIGGER update_posts_updated_at
  BEFORE UPDATE ON posts
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ─────────────────────────────────────────────────────────────────────────────
-- INGESTION CURSORS
-- Stores the last page token / offset per account+target so ingestion can
-- resume after interruption without re-fetching from the start.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ingestion_cursors (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  social_account_id   UUID NOT NULL REFERENCES social_accounts(id) ON DELETE CASCADE,
  cursor_type         VARCHAR(50) NOT NULL,   -- 'channel_videos' | 'video_comments'
  target_id           VARCHAR(255) NOT NULL,  -- channel ID or video ID
  page_token          TEXT,                   -- YouTube next page token (NULL = start over)
  total_fetched       INT NOT NULL DEFAULT 0,
  last_updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  UNIQUE (social_account_id, cursor_type, target_id)
);

CREATE INDEX IF NOT EXISTS idx_cursors_account ON ingestion_cursors(social_account_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- INGESTION JOB LOG
-- Audit trail for every ingestion run (success, partial, failure, retry)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TYPE ingestion_job_status AS ENUM (
  'running',
  'completed',
  'partial',      -- stopped mid-way (e.g. rate limited) but saved progress
  'failed',
  'retrying'
);

CREATE TABLE IF NOT EXISTS ingestion_job_log (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  social_account_id   UUID NOT NULL REFERENCES social_accounts(id) ON DELETE CASCADE,
  job_type            VARCHAR(50) NOT NULL,   -- 'channel_videos' | 'video_comments'
  target_id           VARCHAR(255) NOT NULL,

  status              ingestion_job_status NOT NULL DEFAULT 'running',
  items_fetched       INT NOT NULL DEFAULT 0,
  items_saved         INT NOT NULL DEFAULT 0,
  api_calls_made      INT NOT NULL DEFAULT 0,
  quota_units_used    INT NOT NULL DEFAULT 0,   -- YouTube Data API quota tracking

  -- Error / retry bookkeeping
  attempt_number      INT NOT NULL DEFAULT 1,
  max_attempts        INT NOT NULL DEFAULT 3,
  error_code          VARCHAR(100),
  error_message       TEXT,
  next_retry_at       TIMESTAMPTZ,

  started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at         TIMESTAMPTZ,

  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ingest_log_account ON ingestion_job_log(social_account_id);
CREATE INDEX IF NOT EXISTS idx_ingest_log_status  ON ingestion_job_log(status);
CREATE INDEX IF NOT EXISTS idx_ingest_log_retry   ON ingestion_job_log(next_retry_at)
  WHERE next_retry_at IS NOT NULL AND status = 'retrying';


