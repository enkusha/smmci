-- Migration: 013_create_workspace_alert_settings.sql
-- Per-workspace alert thresholds used by the analysis worker.

CREATE TABLE IF NOT EXISTS workspace_alert_settings (
  workspace_id UUID PRIMARY KEY REFERENCES workspaces(id) ON DELETE CASCADE,

  negative_sentiment_pct NUMERIC(5,2) NOT NULL DEFAULT 40.0,
  low_average_sentiment_score NUMERIC(5,2) NOT NULL DEFAULT -0.35,
  spam_pct NUMERIC(5,2) NOT NULL DEFAULT 25.0,
  min_comments INT NOT NULL DEFAULT 10,

  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CHECK (negative_sentiment_pct >= 0 AND negative_sentiment_pct <= 100),
  CHECK (spam_pct >= 0 AND spam_pct <= 100),
  CHECK (low_average_sentiment_score >= -1 AND low_average_sentiment_score <= 1),
  CHECK (min_comments >= 1)
);

CREATE TRIGGER update_workspace_alert_settings_updated_at
  BEFORE UPDATE ON workspace_alert_settings
  FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
