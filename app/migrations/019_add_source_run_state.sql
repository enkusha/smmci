-- 019_add_source_run_state.sql
-- Track each source's collection run so the UI can show live progress
-- (queued -> collecting -> idle, or failed).

ALTER TABLE sources ADD COLUMN IF NOT EXISTS run_state VARCHAR(12) NOT NULL DEFAULT 'idle';
ALTER TABLE sources ADD COLUMN IF NOT EXISTS run_state_at TIMESTAMPTZ;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS run_error TEXT;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sources_run_state_check') THEN
    ALTER TABLE sources ADD CONSTRAINT sources_run_state_check
      CHECK (run_state IN ('idle', 'queued', 'collecting', 'failed'));
  END IF;
END $$;
