-- Migration: 012_create_analysis_worker_runs.sql
-- Tracks manually or continuously launched analysis worker runs.

CREATE TABLE IF NOT EXISTS analysis_worker_runs (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id      UUID REFERENCES workspaces(id) ON DELETE SET NULL,
  workspace_name    TEXT,
  status            VARCHAR(20) NOT NULL DEFAULT 'queued',
  processed_count   INT NOT NULL DEFAULT 0,
  error_message     TEXT,
  started_at        TIMESTAMPTZ,
  completed_at      TIMESTAMPTZ,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_analysis_worker_runs_workspace
  ON analysis_worker_runs(workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_analysis_worker_runs_status
  ON analysis_worker_runs(status);

CREATE TRIGGER update_analysis_worker_runs_updated_at
  BEFORE UPDATE ON analysis_worker_runs
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
