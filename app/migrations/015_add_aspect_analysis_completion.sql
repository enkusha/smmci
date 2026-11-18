-- Track when a comment last passed the ABSA aspect gate.
-- This lets the worker avoid writing fake neutral rows for irrelevant aspects
-- while still knowing that the comment has already been checked.

ALTER TABLE youtube_comments
ADD COLUMN IF NOT EXISTS aspect_analysis_completed_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_comments_aspect_analysis_completed
  ON youtube_comments(aspect_analysis_completed_at);
