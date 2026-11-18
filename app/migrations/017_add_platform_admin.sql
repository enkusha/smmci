-- 017_add_platform_admin.sql
-- Platform-level administrator role + audit log of admin actions.
-- Workspace roles (owner/editor/viewer) are unchanged.

ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS admin_audit_log (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  admin_id        UUID REFERENCES users(id) ON DELETE SET NULL,
  admin_email     VARCHAR(255) NOT NULL,          -- kept even if the admin is deleted
  action          VARCHAR(64)  NOT NULL,
  target_user_id  UUID,                            -- no FK: the target may be deleted
  target_email    VARCHAR(255),
  details         JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_admin_audit_log_created_at ON admin_audit_log(created_at DESC);

-- Fix: sources.added_by is ON DELETE SET NULL but was NOT NULL, so deleting a
-- user who had added a source failed. Allow NULL ("added by a deleted user").
ALTER TABLE sources ALTER COLUMN added_by DROP NOT NULL;
