-- Sample test data for one complete user scenario
-- Run in the postgres database for this project.

INSERT INTO users (id, email, display_name, avatar_url, is_active, is_verified)
VALUES (
  '00000000-0000-0000-0000-000000000001',
  'alice@example.com',
  'Alice Example',
  'https://example.com/avatar.png',
  TRUE,
  TRUE
);

INSERT INTO user_passwords (user_id, password_hash)
VALUES (
  '00000000-0000-0000-0000-000000000001',
  '$2b$12$abcdefghijklmnopqrstuv'
);

INSERT INTO email_verification_tokens (id, user_id, token, expires_at, used_at)
VALUES (
  '00000000-0000-0000-0000-00000000000e',
  '00000000-0000-0000-0000-000000000001',
  'email-verify-token-123',
  NOW() + INTERVAL '1 day',
  NULL
);

INSERT INTO password_reset_tokens (id, user_id, token, expires_at, used_at)
VALUES (
  '00000000-0000-0000-0000-00000000000f',
  '00000000-0000-0000-0000-000000000001',
  'pw-reset-token-123',
  NOW() + INTERVAL '1 hour',
  NULL
);

INSERT INTO user_sessions (id, user_id, session_token, ip_address, user_agent, expires_at)
VALUES (
  '00000000-0000-0000-0000-00000000000d',
  '00000000-0000-0000-0000-000000000001',
  'session-token-abc',
  '127.0.0.1',
  'Mozilla/5.0 (Test)',
  NOW() + INTERVAL '7 days'
);

INSERT INTO social_accounts (
  id,
  user_id,
  platform,
  platform_user_id,
  platform_username,
  platform_email,
  avatar_url,
  access_token,
  refresh_token,
  token_type,
  scope,
  expires_at,
  is_active
) VALUES (
  '00000000-0000-0000-0000-000000000002',
  '00000000-0000-0000-0000-000000000001',
  'youtube',
  'UC1234567890',
  'Alice YT',
  'alice@example.com',
  'https://example.com/yt-avatar.png',
  'sample-access-token',
  'sample-refresh-token',
  'Bearer',
  'https://www.googleapis.com/auth/youtube.readonly',
  NOW() + INTERVAL '1 hour',
  TRUE
);

INSERT INTO oauth_states (state, user_id, platform, expires_at)
VALUES (
  'sample-oauth-state-123',
  '00000000-0000-0000-0000-000000000001',
  'youtube',
  NOW() + INTERVAL '10 minutes'
);

INSERT INTO workspaces (id, owner_id, name, description, is_active)
VALUES (
  '00000000-0000-0000-0000-000000000003',
  '00000000-0000-0000-0000-000000000001',
  'Alice Analysis',
  'Workspace for testing ingestion and sentiment analysis.',
  TRUE
);

INSERT INTO workspace_members (id, workspace_id, user_id, role, invited_by)
VALUES (
  '00000000-0000-0000-0000-00000000000a',
  '00000000-0000-0000-0000-000000000003',
  '00000000-0000-0000-0000-000000000001',
  'owner',
  '00000000-0000-0000-0000-000000000001'
);

INSERT INTO sources (
  id,
  workspace_id,
  added_by,
  platform,
  platform_channel_id,
  channel_url,
  channel_name,
  channel_thumbnail,
  status,
  ingest_interval_hours,
  max_videos_per_run,
  max_comments_per_video
) VALUES (
  '00000000-0000-0000-0000-000000000004',
  '00000000-0000-0000-0000-000000000003',
  '00000000-0000-0000-0000-000000000001',
  'youtube',
  'UC1234567890',
  'https://www.youtube.com/channel/UC1234567890',
  'Alice Channel',
  'https://example.com/channel-thumbnail.png',
  'active',
  24,
  10,
  100
);

INSERT INTO posts (
  id,
  social_account_id,
  source_id,
  platform,
  platform_post_id,
  post_type,
  title,
  description,
  thumbnail_url,
  published_at,
  view_count,
  like_count,
  comment_count,
  comments_ingested,
  next_ingest_at
) VALUES (
  '00000000-0000-0000-0000-000000000005',
  '00000000-0000-0000-0000-000000000002',
  '00000000-0000-0000-0000-000000000004',
  'youtube',
  'abc123video',
  'video',
  'Test Video Title',
  'This is a test video description.',
  'https://example.com/video-thumb.png',
  NOW() - INTERVAL '1 day',
  100,
  5,
  10,
  TRUE,
  NOW() + INTERVAL '1 day'
);

INSERT INTO ingestion_cursors (
  id,
  social_account_id,
  source_id,
  cursor_type,
  target_id,
  page_token,
  total_fetched
) VALUES (
  '00000000-0000-0000-0000-00000000000b',
  '00000000-0000-0000-0000-000000000002',
  '00000000-0000-0000-0000-000000000004',
  'video_comments',
  'abc123video',
  'PAGE_TOKEN_SAMPLE',
  0
);

INSERT INTO ingestion_job_log (
  id,
  social_account_id,
  source_id,
  job_type,
  target_id,
  status,
  items_fetched,
  items_saved,
  api_calls_made,
  quota_units_used,
  attempt_number,
  max_attempts,
  error_code,
  error_message,
  next_retry_at,
  started_at,
  finished_at
) VALUES (
  '00000000-0000-0000-0000-00000000000c',
  '00000000-0000-0000-0000-000000000002',
  '00000000-0000-0000-0000-000000000004',
  'video_comments',
  'abc123video',
  'completed',
  10,
  10,
  1,
  1,
  1,
  3,
  NULL,
  NULL,
  NULL,
  NOW() - INTERVAL '30 minutes',
  NOW() - INTERVAL '29 minutes'
);

INSERT INTO analysis_jobs (
  id,
  user_id,
  social_account_id,
  target_type,
  target_id,
  target_title,
  status,
  max_comments,
  language_filter,
  total_comments,
  positive_count,
  neutral_count,
  negative_count,
  avg_sentiment,
  sentiment_label
) VALUES (
  '00000000-0000-0000-0000-000000000006',
  '00000000-0000-0000-0000-000000000001',
  '00000000-0000-0000-0000-000000000002',
  'video',
  'abc123video',
  'Test Video Title',
  'completed',
  100,
  'en',
  1,
  1,
  0,
  0,
  0.8,
  'positive'
);

INSERT INTO youtube_comments (
  id,
  job_id,
  youtube_comment_id,
  author_name,
  author_channel_id,
  text_original,
  text_cleaned,
  like_count,
  reply_count,
  is_reply,
  published_at,
  sentiment_score,
  sentiment_label,
  sentiment_confidence,
  topics,
  image_url,
  detected_language,
  text_sentiment_score,
  image_sentiment_score,
  combined_sentiment_score
) VALUES (
  '00000000-0000-0000-0000-000000000007',
  '00000000-0000-0000-0000-000000000006',
  'yt-comment-123',
  'Commenter One',
  'UC1111111111',
  'Great video, I loved it!',
  'great video i loved it',
  5,
  0,
  FALSE,
  NOW() - INTERVAL '23 hours',
  0.8,
  'positive',
  0.95,
  ARRAY['quality','battery'],
  'https://example.com/comment-image.png',
  'en',
  0.85,
  0.0,
  0.85
);

INSERT INTO aspects (
  id,
  workspace_id,
  name,
  description,
  is_active,
  created_by
) VALUES (
  '00000000-0000-0000-0000-000000000008',
  '00000000-0000-0000-0000-000000000003',
  'video quality',
  'Aspect for video and production quality feedback.',
  TRUE,
  '00000000-0000-0000-0000-000000000001'
);

INSERT INTO comment_aspect_scores (
  id,
  comment_id,
  aspect_id,
  sentiment_score,
  sentiment_label,
  confidence,
  relevant_span
) VALUES (
  '00000000-0000-0000-0000-000000000009',
  '00000000-0000-0000-0000-000000000007',
  '00000000-0000-0000-0000-000000000008',
  0.9,
  'positive',
  0.92,
  'Great video'
);

INSERT INTO aspect_summaries (
  id,
  workspace_id,
  source_id,
  aspect_id,
  total_mentions,
  positive_count,
  neutral_count,
  negative_count,
  avg_score
) VALUES (
  '00000000-0000-0000-0000-00000000000a',
  '00000000-0000-0000-0000-000000000003',
  '00000000-0000-0000-0000-000000000004',
  '00000000-0000-0000-0000-000000000008',
  1,
  1,
  0,
  0,
  0.9
);

INSERT INTO aspect_sentiments (
  id,
  comment_id,
  aspect_id,
  sentiment_score,
  sentiment_label,
  confidence
) VALUES (
  1,
  '00000000-0000-0000-0000-000000000007',
  '00000000-0000-0000-0000-000000000008',
  0.9,
  'positive',
  0.92
);

INSERT INTO aspect_aggregates (
  id,
  source_id,
  aspect_id,
  total_comments,
  positive_count,
  neutral_count,
  negative_count,
  avg_sentiment
) VALUES (
  1,
  '00000000-0000-0000-0000-000000000004',
  '00000000-0000-0000-0000-000000000008',
  1,
  1,
  0,
  0,
  0.9
);

INSERT INTO post_sentiment (
  post_id,
  thumbnail_url,
  vision_sentiment_label,
  vision_sentiment_confidence,
  vision_sentiment_score,
  ocr_text,
  ocr_confidence,
  detected_objects,
  dominant_colors,
  combined_text,
  summary
) VALUES (
  '00000000-0000-0000-0000-000000000005',
  'https://example.com/video-thumb.png',
  'positive',
  0.85,
  0.8,
  'Example OCR text',
  0.9,
  '["camera","stage"]',
  '#ff0000,#00ff00',
  'Positive video with clear visuals.',
  'This video looks great and is easy to follow.'
);
