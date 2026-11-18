"""
Export a balanced sample of analysed comments into labelling sheets.

Creates, in the output folder:
  labels_A.xlsx, labels_B.xlsx, labels_C.xlsx  – one per annotator (same comments,
      same order). Each person labels alone; the system's labels are NOT shown,
      so they cannot influence the annotators.
  manifest.csv  – kept by the team (not for annotators): comment id, detected
      language, the system's labels at export time, and a train/validation/test
      split for later fine-tuning. Used by scripts/score_labels.py.

Only comments the models have analysed are exported (progress 100%), never the
temporary keyword labels. Author names and IDs are not exported, and @handles
in the text are replaced by @user.

Usage (backend virtualenv active, PostgreSQL running):
  python -m scripts.export_labelling_sheet --size 1500 --out labelling/
  python -m scripts.export_labelling_sheet --size 400 --workspace "social media monitoring"
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.db.pool import close_pool, fetch, init_pool

# Share of the sample per language group (Romanized Amharic is over-sampled
# because it is rare in real data but is the hardest case for the models).
TARGET_SHARE = {"am": 0.40, "am-latn": 0.25, "en": 0.20, "other": 0.15}
SPLIT_SHARE = (("train", 0.70), ("validation", 0.15), ("test", 0.15))
ANNOTATORS = ("A", "B", "C")

SENTIMENT_CHOICES = "positive,neutral,negative,skip"
LANGUAGE_CHOICES = "am,am-latn,en,ti,om,mixed,emoji-only,other"

GUIDELINES = [
    ("General", "Label each comment ALONE. Do not look at the other team members' files and do not discuss comments until everyone has finished."),
    ("General", "Judge the writer's attitude towards the video, the person in it or the topic — not whether you agree."),
    ("positive", "Praise, love, admiration, thanks, support, blessing, prayer for the person. Examples: \"ተባረክ\", \"የኔ ጀግና\", \"betam konjo\", \"God bless you\", \"Amen\"."),
    ("negative", "Criticism, insult, anger, complaint, disappointment, mockery. Examples: \"ውሸታም\", \"boring\", \"ምቀኛ\"."),
    ("neutral", "Questions, facts, information, timestamps, greetings or names without an opinion. Examples: \"መፅሐፉን የት ላግኘው?\", \"1:27\", \"Hello from Adama\"."),
    ("Mixed", "If a comment has both, choose the feeling that dominates (often the part after \"but / ግን\"). If you really cannot decide, choose neutral."),
    ("Sadness / condolence", "Sad news with support for the person (\"ነፍስ ይማር, God comfort you\") is POSITIVE (supportive attitude). Sadness that blames or complains is negative."),
    ("Emoji only", "❤ 🙏 🔥 👏 😍 🥰 = positive; 😡 👎 🤮 = negative; 😂 alone or unclear emoji = neutral."),
    ("Sarcasm", "Label the intended meaning (\"Great job, again late 🙄\" is negative)."),
    ("skip", "Use skip only if you cannot understand the comment at all (unknown language, unreadable) or it is spam/advertising."),
    ("Language column", "am = Amharic in Ge'ez letters; am-latn = Amharic in Latin letters; en = English; ti = Tigrinya; om = Afaan Oromo; mixed = two languages in one comment; emoji-only = no words."),
    ("Notes", "Optional: write the aspect the comment talks about (voice, video, presenter, price …) or anything unusual."),
]

_HANDLE = re.compile(r"@[\w.\-]+")


def language_group(code: str | None) -> str:
    return code if code in ("am", "am-latn", "en") else "other"


def allocate(groups: dict[str, list], size: int) -> dict[str, int]:
    """Quota per group from TARGET_SHARE; unused quota goes to groups that have more."""
    quota = {g: min(len(groups.get(g, [])), round(size * share)) for g, share in TARGET_SHARE.items()}
    remaining = size - sum(quota.values())
    while remaining > 0:
        spare = [g for g in TARGET_SHARE if len(groups.get(g, [])) > quota[g]]
        if not spare:
            break
        for g in spare:
            if remaining == 0:
                break
            quota[g] += 1
            remaining -= 1
    return quota


async def load_comments(workspace: str | None) -> list[dict]:
    args: list = []
    where = "yc.aspect_analysis_completed_at IS NOT NULL AND length(trim(yc.text_original)) > 0"
    if workspace:
        args.append(workspace)
        where += " AND (w.name = $1 OR w.id::text = $1)"
    rows = await fetch(
        f"""
        SELECT yc.id, yc.text_original, yc.detected_language, yc.sentiment_label,
               yc.sentiment_confidence, yc.is_spam, s.id AS source_id,
               COALESCE(s.video_title, s.channel_name, s.channel_url) AS source_name
        FROM youtube_comments yc
        JOIN analysis_jobs aj ON aj.id = yc.job_id
        JOIN sources s ON s.id = aj.source_id
        JOIN workspaces w ON w.id = s.workspace_id
        WHERE {where}
        """,
        *args,
    )
    seen: set[str] = set()
    out = []
    for r in rows:
        key = re.sub(r"\s+", " ", r["text_original"].strip().lower())
        if key in seen:  # identical comments are labelled once
            continue
        seen.add(key)
        out.append(dict(r))
    return out


def write_sheet(path: Path, annotator: str, sample: list[dict]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Labels"
    headers = ["No", "Comment ID", "Detected language", "Comment", "Sentiment", "Language (your judgement)", "Notes"]
    ws.append(headers)
    head_fill = PatternFill("solid", fgColor="1F3864")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for i, row in enumerate(sample, 1):
        ws.append([i, row["code"], row["detected_language"] or "unknown", row["text"], "", "", ""])
    for col, width in zip("ABCDEFG", (6, 12, 12, 70, 14, 16, 30)):
        ws.column_dimensions[col].width = width
    for r in ws.iter_rows(min_row=2, min_col=4, max_col=4):
        r[0].alignment = Alignment(wrap_text=True, vertical="top")
    last = len(sample) + 1
    dv_sent = DataValidation(type="list", formula1=f'"{SENTIMENT_CHOICES}"', allow_blank=True,
                             showErrorMessage=True, errorTitle="Choose a label",
                             error="Use positive, neutral, negative or skip.")
    dv_lang = DataValidation(type="list", formula1=f'"{LANGUAGE_CHOICES}"', allow_blank=True)
    ws.add_data_validation(dv_sent)
    ws.add_data_validation(dv_lang)
    dv_sent.add(f"E2:E{last}")
    dv_lang.add(f"F2:F{last}")
    ws.freeze_panes = "E2"

    g = wb.create_sheet("Guidelines")
    g.append(["Topic", "Rule"])
    for cell in g[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
    for topic, rule in GUIDELINES:
        g.append([topic, rule])
    g.column_dimensions["A"].width = 22
    g.column_dimensions["B"].width = 110
    for r in g.iter_rows(min_row=2, min_col=2, max_col=2):
        r[0].alignment = Alignment(wrap_text=True, vertical="top")
    g.append([])
    g.append(["Annotator", annotator])
    wb.save(path)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=int, default=1500, help="number of comments to label")
    parser.add_argument("--workspace", default=None, help="workspace name or id (default: all)")
    parser.add_argument("--out", default="labelling", help="output folder")
    parser.add_argument("--seed", type=int, default=42, help="random seed (same seed = same sample)")
    args = parser.parse_args()

    await init_pool()
    try:
        comments = await load_comments(args.workspace)
    finally:
        await close_pool()
    if not comments:
        raise SystemExit("No analysed comments found. Collect comments and wait until analysis reaches 100%.")

    rng = random.Random(args.seed)
    groups: dict[str, list] = defaultdict(list)
    for c in comments:
        groups[language_group(c["detected_language"])].append(c)
    quota = allocate(groups, args.size)
    sample = []
    for g, n in quota.items():
        sample.extend(rng.sample(groups.get(g, []), n))
    rng.shuffle(sample)

    # Stratified split per language group for later fine-tuning.
    by_group: dict[str, list] = defaultdict(list)
    for c in sample:
        by_group[language_group(c["detected_language"])].append(c)
    for members in by_group.values():
        rng.shuffle(members)
        start = 0
        for i, (name, share) in enumerate(SPLIT_SHARE):
            end = len(members) if i == len(SPLIT_SHARE) - 1 else start + round(len(members) * share)
            for c in members[start:end]:
                c["split"] = name
            start = end

    for i, c in enumerate(sample, 1):
        c["code"] = f"C{i:04d}"
        c["text"] = _HANDLE.sub("@user", c["text_original"].strip())

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for a in ANNOTATORS:
        write_sheet(out / f"labels_{a}.xlsx", a, sample)
    with open(out / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["code", "comment_id", "source_id", "detected_language", "language_group",
                    "system_sentiment", "system_confidence", "is_spam", "split", "text"])
        for c in sample:
            w.writerow([c["code"], c["id"], c["source_id"], c["detected_language"] or "unknown",
                        language_group(c["detected_language"]), c["sentiment_label"],
                        f"{float(c['sentiment_confidence'] or 0):.3f}", c["is_spam"], c["split"], c["text"]])

    print(f"Available analysed comments (unique): {len(comments)}")
    print("Available per language group:", {g: len(v) for g, v in sorted(groups.items())})
    print(f"Exported {len(sample)} comments:", dict(Counter(language_group(c['detected_language']) for c in sample)))
    print("Split:", dict(Counter(c["split"] for c in sample)))
    if len(sample) < args.size:
        print(f"Note: only {len(sample)} of the requested {args.size} were available. Collect more videos for a bigger sample.")
    print(f"Files written to {out.resolve()}: labels_A.xlsx, labels_B.xlsx, labels_C.xlsx, manifest.csv")


if __name__ == "__main__":
    asyncio.run(main())
