-- Migration: 014_create_workspace_brand_identity.sql
-- Connect a workspace to the brand owner's YouTube account and aliases.

ALTER TABLE workspaces
  ADD COLUMN IF NOT EXISTS primary_social_account_id UUID REFERENCES social_accounts(id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS workspace_brand_aliases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  alias TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

  CHECK (length(trim(alias)) > 0),
  CHECK (length(alias) <= 120)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_workspace_brand_aliases_unique
  ON workspace_brand_aliases(workspace_id, lower(trim(alias)));

CREATE INDEX IF NOT EXISTS idx_workspace_brand_aliases_workspace
  ON workspace_brand_aliases(workspace_id);
