-- Migration: 007_add_youtube_comments_unique_index.sql
-- Prevent duplicate YouTube comments from being inserted for the same ingestion job.

CREATE UNIQUE INDEX IF NOT EXISTS youtube_comments_job_comment_key
ON youtube_comments (job_id, youtube_comment_id);
