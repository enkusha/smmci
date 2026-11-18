-- 020_add_user_sessions.sql
-- Server-side sessions. The browser cookie now carries only a random session
-- token; the session itself lives in user_sessions, so it can be revoked
-- (logout, password change/reset, deactivation, "sign out other devices") and
-- expires on the server after inactivity.
--
-- user_sessions was created in 000_create_users.sql but never used by the
-- code (signed cookies held the user id). It is upgraded here:
--   * session_token now stores the SHA-256 hash of the cookie token – the raw
--     token is never stored, so a database leak gives no usable cookies;
--   * revoked_at / revoked_reason record how a session ended;
--   * ip_address becomes TEXT (proxy headers are not always valid INET).

ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMPTZ;
ALTER TABLE user_sessions ADD COLUMN IF NOT EXISTS revoked_reason TEXT;
ALTER TABLE user_sessions ALTER COLUMN ip_address TYPE TEXT USING ip_address::text;
COMMENT ON COLUMN user_sessions.session_token IS 'SHA-256 hash of the session cookie token';

CREATE INDEX IF NOT EXISTS idx_user_sessions_user_active
    ON user_sessions (user_id) WHERE revoked_at IS NULL;

-- Login attempts, for brute-force lockout.
CREATE TABLE IF NOT EXISTS login_attempts (
    id           BIGSERIAL PRIMARY KEY,
    email        TEXT NOT NULL,
    ip_address   TEXT,
    success      BOOLEAN NOT NULL,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_login_attempts_email_time
    ON login_attempts (email, attempted_at DESC);
