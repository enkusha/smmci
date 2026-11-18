-- Migration: 010_add_post_sentiment_table.sql
-- Store vision/thumbnail analysis results per post

CREATE TABLE IF NOT EXISTS post_sentiment (
    id                          SERIAL PRIMARY KEY,
    post_id                     UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,

    -- Thumbnail info
    thumbnail_url               TEXT,

    -- Vision sentiment
    vision_sentiment_label      VARCHAR(20),
    vision_sentiment_confidence REAL,
    vision_sentiment_score      REAL,           -- -1.0 to 1.0

    -- OCR results from thumbnail
    ocr_text                    TEXT,
    ocr_confidence              REAL,

    -- Image analysis results
    detected_objects           TEXT,            -- JSON string of object list
    dominant_colors             TEXT,            -- comma-separated hex codes

    -- Multimodal fusion
    combined_text               TEXT,
    summary                     TEXT,

    -- Timestamps
    processed_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (post_id)
);

CREATE INDEX IF NOT EXISTS idx_post_sentiment_post_id ON post_sentiment(post_id);