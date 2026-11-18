-- Migration: 011_create_alerts.sql
-- Alerts table for workspace notifications (spam spikes, sentiment anomalies, etc.)
-- Run AFTER existing migrations

CREATE TABLE IF NOT EXISTS alerts (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  source_id       UUID REFERENCES sources(id) ON DELETE SET NULL,

  title           VARCHAR(255) NOT NULL,
  message         TEXT,
  detail          TEXT,

  severity        VARCHAR(20) NOT NULL DEFAULT 'low',  -- 'low', 'medium', 'high'
  status          VARCHAR(20) NOT NULL DEFAULT 'new', -- 'new', 'acknowledged', 'resolved'

  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  acknowledged_at TIMESTAMPTZ,
  acknowledged_by UUID REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_alerts_workspace ON alerts(workspace_id);
CREATE INDEX IF NOT EXISTS idx_alerts_status   ON alerts(status);
CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts(severity);
CREATE INDEX IF NOT EXISTS idx_alerts_created  ON alerts(created_at DESC);