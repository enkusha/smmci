-- 018_add_video_sources.sql
-- A source can now be a whole channel (existing behaviour) or a single video.
-- Video sources skip the channel video listing (search.list, 100 quota units)
-- and only collect that one video's comments.

ALTER TABLE sources ADD COLUMN IF NOT EXISTS source_type VARCHAR(10) NOT NULL DEFAULT 'channel';
ALTER TABLE sources ADD COLUMN IF NOT EXISTS platform_video_id VARCHAR(32);
ALTER TABLE sources ADD COLUMN IF NOT EXISTS video_title TEXT;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sources_source_type_check') THEN
    ALTER TABLE sources ADD CONSTRAINT sources_source_type_check CHECK (source_type IN ('channel', 'video'));
  END IF;
END $$;

-- The old rule "one source per channel per workspace" would block adding two
-- videos from the same channel (or a video from a channel already monitored).
-- Uniqueness is now per type: one channel source per channel, one video
-- source per video.
ALTER TABLE sources DROP CONSTRAINT IF EXISTS sources_workspace_id_platform_platform_channel_id_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_sources_channel
  ON sources (workspace_id, platform, platform_channel_id)
  WHERE source_type = 'channel';

CREATE UNIQUE INDEX IF NOT EXISTS uq_sources_video
  ON sources (workspace_id, platform, platform_video_id)
  WHERE source_type = 'video';
