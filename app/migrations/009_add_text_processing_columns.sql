-- Migration: 009_add_text_processing_columns.sql
-- Add spam detection columns for text processing pipeline

ALTER TABLE youtube_comments
ADD COLUMN IF NOT EXISTS is_spam BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS spam_score REAL DEFAULT 0.0;