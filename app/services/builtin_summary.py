# app/services/builtin_summary.py
"""
Built-in (rule-based) narrative summary for a source.

Writes a short, readable paragraph from the source's own statistics:
overall sentiment, aspect sentiment, language mix and spam. It needs no
external AI service, costs nothing, works offline and gives the same output
for the same data, so it is reliable for demos and reproducible in reports.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.db.pool import fetch, fetchrow

MODEL_NAME = "built-in (rule-based)"
MIN_COMMENTS = 5
NOT_ENOUGH_DATA_MESSAGE = (
    "Not enough analysed comments to write a summary yet "
    f"(at least {MIN_COMMENTS} are needed). Run ingestion and analysis first."
)

LANGUAGE_NAMES = {
    "am": "Amharic (Ethiopic script)",
    "am-latn": "Romanized Amharic",
    "en": "English",
}


@dataclass
class SourceStats:
    total: int = 0
    positive: int = 0
    neutral: int = 0
    negative: int = 0
    spam: int = 0
    languages: dict[str, int] = field(default_factory=dict)


def _pct(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def build_summary(source_name: str, stats: SourceStats, aspects: list[dict]) -> str:
    """Pure function: statistics in, paragraph out (unit-tested)."""
    n = stats.total
    if n < MIN_COMMENTS:
        return NOT_ENOUGH_DATA_MESSAGE

    pos, neu, neg = _pct(stats.positive, n), _pct(stats.neutral, n), _pct(stats.negative, n)
    sentences: list[str] = []

    # 1. Overall sentiment
    dominant = max(
        (("positive", stats.positive), ("neutral", stats.neutral), ("negative", stats.negative)),
        key=lambda kv: kv[1],
    )[0]
    sentences.append(
        f"Across {n} analysed comments on {source_name}, the audience reaction is mostly {dominant} "
        f"({pos}% positive, {neu}% neutral and {neg}% negative)."
    )

    # 2. Balance between positive and negative opinions
    opinionated = stats.positive + stats.negative
    if opinionated == 0:
        sentences.append("Almost no comments express a clear opinion either way.")
    elif stats.negative == 0:
        sentences.append("No negative comments were found among those that express an opinion.")
    elif stats.positive >= 2 * stats.negative:
        ratio = stats.positive / stats.negative
        sentences.append(
            f"Positive opinions clearly outweigh negative ones, by about {ratio:.1f} to 1."
        )
    elif stats.negative >= 2 * stats.positive:
        ratio = stats.negative / max(stats.positive, 1)
        sentences.append(
            f"Negative opinions clearly outweigh positive ones, by about {ratio:.1f} to 1, "
            "which may need attention."
        )
    else:
        sentences.append("Positive and negative opinions are fairly balanced.")

    if neu >= 60:
        sentences.append(
            "A large share of comments is neutral, such as questions, greetings or short remarks "
            "without a clear opinion."
        )

    # 3. Aspects
    mentioned = [a for a in aspects if int(a.get("total_mentions") or 0) > 0]
    if mentioned:
        def share(a: dict, key: str) -> float:
            return int(a.get(key) or 0) / max(int(a.get("total_mentions") or 0), 1)

        praised = max(mentioned, key=lambda a: (share(a, "positive_count"), a["total_mentions"]))
        criticised = max(mentioned, key=lambda a: (share(a, "negative_count"), a["total_mentions"]))
        most = max(mentioned, key=lambda a: a["total_mentions"])
        sentences.append(
            f"The most discussed aspect is {most['aspect_name']} ({most['total_mentions']} mentions)."
        )
        if share(praised, "positive_count") > 0:
            sentences.append(
                f"{praised['aspect_name'].capitalize()} receives the most praise "
                f"({_pct(int(praised['positive_count']), int(praised['total_mentions']))}% positive)"
                + (
                    f", while {criticised['aspect_name']} draws the most criticism "
                    f"({_pct(int(criticised['negative_count']), int(criticised['total_mentions']))}% negative)."
                    if share(criticised, "negative_count") > 0 and criticised is not praised
                    else "."
                )
            )
        elif share(criticised, "negative_count") > 0:
            sentences.append(
                f"{criticised['aspect_name'].capitalize()} draws the most criticism "
                f"({_pct(int(criticised['negative_count']), int(criticised['total_mentions']))}% negative)."
            )
    elif aspects:
        names = _join([a["aspect_name"] for a in aspects[:5]])
        sentences.append(
            f"None of the tracked aspects ({names}) are mentioned, so the feedback concerns "
            "the content in general."
        )

    # 4. Language mix
    known = [(code, count) for code, count in stats.languages.items() if code in LANGUAGE_NAMES and count]
    known.sort(key=lambda kv: -kv[1])
    if known:
        parts = [f"{LANGUAGE_NAMES[code]} ({_pct(count, n)}%)" for code, count in known]
        other = n - sum(count for _, count in known)
        if _pct(other, n) >= 5:
            parts.append(
                f"other or unidentified languages ({_pct(other, n)}%, often emoji-only or very short comments)"
            )
        sentences.append(f"Comments are written mainly in {_join(parts)}.")

    # 5. Spam
    if stats.spam:
        sentences.append(f"{stats.spam} comments ({_pct(stats.spam, n)}%) were flagged as possible spam.")
    else:
        sentences.append("No spam was detected.")

    return " ".join(sentences)


async def collect_source_stats(source_id: UUID) -> SourceStats:
    """Aggregate this source's comments (same join as the comments page)."""
    base = """
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN posts p ON p.source_id = aj.source_id AND p.platform_post_id = aj.target_id
        WHERE p.source_id = $1 AND yc.sentiment_label IS NOT NULL
    """
    row = await fetchrow(
        f"""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE yc.sentiment_label = 'positive') AS positive,
               COUNT(*) FILTER (WHERE yc.sentiment_label = 'neutral')  AS neutral,
               COUNT(*) FILTER (WHERE yc.sentiment_label = 'negative') AS negative,
               COUNT(*) FILTER (WHERE COALESCE(yc.spam_score, 0) > 0.3) AS spam
        {base}
        """,
        source_id,
    )
    langs = await fetch(
        f"SELECT COALESCE(yc.detected_language, 'unknown') AS lang, COUNT(*) AS n {base} GROUP BY 1",
        source_id,
    )
    return SourceStats(
        total=int(row["total"] or 0),
        positive=int(row["positive"] or 0),
        neutral=int(row["neutral"] or 0),
        negative=int(row["negative"] or 0),
        spam=int(row["spam"] or 0),
        languages={r["lang"]: int(r["n"]) for r in langs},
    )
