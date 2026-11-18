from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path

from app.db.pool import close_pool, fetch, init_pool
from app.services.analysis_pipeline.preprocessing import preprocess_for_analysis


OUT_DIR = Path("data_exports")
CSV_PATH = OUT_DIR / "comments_cleaned_for_colab.csv"
JSONL_PATH = OUT_DIR / "comments_cleaned_for_colab.jsonl"


async def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    await init_pool()
    try:
        rows = await fetch(
            """
            SELECT
                w.id::text AS workspace_id,
                w.name AS workspace_name,
                s.id::text AS source_id,
                COALESCE(s.channel_name, s.channel_url) AS source_name,
                s.platform,
                s.platform_channel_id,
                p.id::text AS post_id,
                p.platform_post_id AS youtube_video_id,
                p.title AS video_title,
                yc.id::text AS comment_id,
                yc.youtube_comment_id,
                COALESCE(yc.author_name, 'Unknown author') AS author_name,
                yc.author_channel_id,
                yc.text_original,
                yc.text_cleaned,
                COALESCE(yc.detected_language, 'unknown') AS detected_language,
                COALESCE(yc.is_spam, FALSE) AS is_spam,
                COALESCE(yc.spam_score, 0) AS spam_score,
                yc.sentiment_label,
                yc.sentiment_score,
                yc.sentiment_confidence,
                COALESCE(yc.topics, ARRAY[]::TEXT[]) AS topics,
                yc.like_count,
                yc.reply_count,
                yc.is_reply,
                yc.published_at,
                yc.created_at AS ingested_at
            FROM youtube_comments yc
            JOIN analysis_jobs aj ON aj.id = yc.job_id
            JOIN sources s ON s.id = aj.source_id
            JOIN workspaces w ON w.id = s.workspace_id
            LEFT JOIN posts p ON p.source_id = s.id
                AND p.platform_post_id = aj.target_id
            ORDER BY w.name, s.created_at, yc.created_at
            """
        )

        records = []
        for row in rows:
            item = dict(row)
            raw_text = item.get("text_original") or ""
            clean_text = item.get("text_cleaned") or preprocess_for_analysis(raw_text)
            topics = list(item.get("topics") or [])

            item["text_cleaned_export"] = clean_text
            item["topics"] = topics
            item["topics_pipe"] = "|".join(topics)
            item["text_length"] = len(raw_text)
            item["clean_text_length"] = len(clean_text)
            item["has_analysis"] = bool(
                item.get("text_cleaned")
                and item.get("topics") is not None
                and item.get("sentiment_label")
            )

            for key in ("published_at", "ingested_at"):
                if item.get(key) is not None:
                    item[key] = item[key].isoformat()

            records.append(item)

        fields = [
            "workspace_id",
            "workspace_name",
            "source_id",
            "source_name",
            "platform",
            "platform_channel_id",
            "post_id",
            "youtube_video_id",
            "video_title",
            "comment_id",
            "youtube_comment_id",
            "author_name",
            "author_channel_id",
            "text_original",
            "text_cleaned",
            "text_cleaned_export",
            "detected_language",
            "is_spam",
            "spam_score",
            "sentiment_label",
            "sentiment_score",
            "sentiment_confidence",
            "topics_pipe",
            "like_count",
            "reply_count",
            "is_reply",
            "published_at",
            "ingested_at",
            "text_length",
            "clean_text_length",
            "has_analysis",
        ]

        with CSV_PATH.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)

        with JSONL_PATH.open("w", encoding="utf-8") as file:
            for item in records:
                file.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")

        print(
            json.dumps(
                {
                    "rows": len(records),
                    "csv": str(CSV_PATH),
                    "jsonl": str(JSONL_PATH),
                },
                indent=2,
            )
        )
    finally:
        await close_pool()


if __name__ == "__main__":
    asyncio.run(main())
