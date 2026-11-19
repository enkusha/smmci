-- 021_add_terms_and_onboarding.sql
-- Record when (and which version of) the Terms of Service and Privacy Policy
-- each user accepted at sign-up, and whether they chose to skip connecting a
-- YouTube account during onboarding (connecting stays available in Settings).

ALTER TABLE users ADD COLUMN IF NOT EXISTS terms_accepted_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS terms_version VARCHAR(20);
ALTER TABLE users ADD COLUMN IF NOT EXISTS youtube_prompt_skipped_at TIMESTAMPTZ;
