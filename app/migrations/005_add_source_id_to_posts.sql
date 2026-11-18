-- Migration: 005_add_source_id_to_posts.sql
-- Add source_id column and UNIQUE constraint for source-scoped posts
-- Run AFTER 004_workspaces_sources_aspects.sql

ALTER TABLE posts
ADD COLUMN IF NOT EXISTS source_id UUID REFERENCES sources(id) ON DELETE CASCADE;

ALTER TABLE posts ALTER COLUMN social_account_id DROP NOT NULL;

CREATE INDEX IF NOT EXISTS idx_posts_source_id ON posts(source_id);

-- Source-scoped unique constraint for posts
DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'posts_source_id_platform_post_id_key'
  ) THEN
    ALTER TABLE posts
    ADD CONSTRAINT posts_source_id_platform_post_id_key
    UNIQUE (source_id, platform_post_id);
  END IF;
END $$;
