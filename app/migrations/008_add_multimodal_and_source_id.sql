-- Migration: 008_add_multimodal_and_source_id.sql
-- Consolidated migration combining:
-- - Add source_id to analysis_jobs
-- - Add multimodal sentiment tables and columns to youtube_comments

-- ─────────────────────────────────────────────────────────────────────────────
-- Add source_id to analysis_jobs
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE analysis_jobs
ADD COLUMN IF NOT EXISTS source_id UUID REFERENCES sources(id) ON DELETE CASCADE;

ALTER TABLE analysis_jobs
ALTER COLUMN social_account_id DROP NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_source_id ON analysis_jobs(source_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- Add image_url and multimodal sentiment columns to youtube_comments
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE youtube_comments
ADD COLUMN IF NOT EXISTS image_url TEXT;

ALTER TABLE youtube_comments
ADD COLUMN IF NOT EXISTS detected_language TEXT,
ADD COLUMN IF NOT EXISTS text_sentiment_score REAL,
ADD COLUMN IF NOT EXISTS image_sentiment_score REAL,
ADD COLUMN IF NOT EXISTS combined_sentiment_score REAL,
ADD COLUMN IF NOT EXISTS sentiment_label TEXT;

-- ─────────────────────────────────────────────────────────────────────────────
-- Create aspect_sentiments table for aspect-based analysis
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS aspect_sentiments (
    id SERIAL PRIMARY KEY,
    comment_id UUID NOT NULL REFERENCES youtube_comments(id) ON DELETE CASCADE,
    aspect_id UUID NOT NULL REFERENCES aspects(id) ON DELETE CASCADE,
    sentiment_score REAL NOT NULL,
    sentiment_label TEXT NOT NULL,
    confidence REAL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_aspect_sentiments_comment_id ON aspect_sentiments(comment_id);
CREATE INDEX IF NOT EXISTS idx_aspect_sentiments_aspect_id ON aspect_sentiments(aspect_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- Update analysis_jobs with multimodal aggregates
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE analysis_jobs
ADD COLUMN IF NOT EXISTS multimodal_positive_count INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS multimodal_neutral_count INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS multimodal_negative_count INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS avg_multimodal_sentiment REAL;

-- ─────────────────────────────────────────────────────────────────────────────
-- Create aspect_aggregates table for incremental aspect-level aggregation
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS aspect_aggregates (
    id SERIAL PRIMARY KEY,
    source_id UUID NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    aspect_id UUID NOT NULL REFERENCES aspects(id) ON DELETE CASCADE,
    total_comments INTEGER DEFAULT 0,
    positive_count INTEGER DEFAULT 0,
    neutral_count INTEGER DEFAULT 0,
    negative_count INTEGER DEFAULT 0,
    avg_sentiment REAL DEFAULT 0.0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(source_id, aspect_id)
);