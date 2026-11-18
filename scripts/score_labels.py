"""
Score the labelled sheets: annotator agreement and system accuracy.

Reads labels_A.xlsx, labels_B.xlsx, labels_C.xlsx and manifest.csv from a folder
(created by scripts/export_labelling_sheet.py) and writes:
  report.md            – agreement, accuracy, macro-F1, per-language and per-class results
  confusion_*.png      – confusion matrices (all comments and per language group)
  gold.csv             – the agreed label for every comment (majority of the annotators)

Gold label = the label chosen by at least 2 of the 3 annotators ("skip" and empty
cells are ignored). Comments without a majority are excluded and counted.

System labels come from manifest.csv (the system at export time). With --current
they are re-read from the database, so you can measure the effect of later
improvements on the SAME labelled comments (before/after table).

Usage:
  python -m scripts.score_labels labelling/
  python -m scripts.score_labels labelling/ --split test        # only the test part
  python -m scripts.score_labels labelling/ --current           # current system labels
"""
from __future__ import annotations

import argparse
import asyncio
import csv
from collections import Counter
from itertools import combinations
from pathlib import Path

try:  # charts are optional: pip install matplotlib
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover
    plt = None
from openpyxl import load_workbook
from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix, precision_recall_fscore_support

LABELS = ["positive", "neutral", "negative"]
LANG_LABELS = ["am", "am-latn", "en"]


def read_sheet(path: Path) -> dict[str, tuple[str | None, str | None]]:
    ws = load_workbook(path, read_only=True)["Labels"]
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not row[1]:
            continue
        sentiment = (str(row[4]).strip().lower() if row[4] else None) or None
        language = (str(row[5]).strip().lower() if row[5] else None) or None
        out[str(row[1])] = (sentiment if sentiment in LABELS + ["skip"] else None, language)
    return out


def fleiss_kappa(items: list[list[str]], categories: list[str]) -> float:
    """Fleiss' kappa for items that each have the same number of ratings."""
    n = len(items[0]) if items else 0
    if not items or n < 2:
        return float("nan")
    counts = [[labels.count(c) for c in categories] for labels in items]
    p_i = [(sum(x * x for x in row) - n) / (n * (n - 1)) for row in counts]
    p_bar = sum(p_i) / len(items)
    p_j = [sum(row[j] for row in counts) / (len(items) * n) for j in range(len(categories))]
    p_e = sum(p * p for p in p_j)
    return (p_bar - p_e) / (1 - p_e) if p_e < 1 else float("nan")


def majority(values: list[str | None]) -> str | None:
    vals = [v for v in values if v and v != "skip"]
    if not vals:
        return None
    label, count = Counter(vals).most_common(1)[0]
    return label if count >= 2 else None


def kappa_meaning(k: float) -> str:
    if k != k:
        return "n/a"
    return ("poor" if k < 0.2 else "fair" if k < 0.4 else "moderate" if k < 0.6
            else "substantial" if k < 0.8 else "almost perfect")


def plot_confusion(y_true, y_pred, title: str, path: Path) -> None:
    if plt is None:
        return
    cm = confusion_matrix(y_true, y_pred, labels=LABELS)
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(3), LABELS)
    ax.set_yticks(range(3), LABELS)
    ax.set_xlabel("System label")
    ax.set_ylabel("Human (gold) label")
    ax.set_title(title, fontsize=10)
    for i in range(3):
        for j in range(3):
            ax.text(j, i, cm[i, j], ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "black")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


async def current_labels(ids: list[str]) -> dict[str, tuple[str, str]]:
    from app.db.pool import close_pool, fetch, init_pool
    await init_pool()
    try:
        rows = await fetch(
            "SELECT id::text AS id, sentiment_label, detected_language FROM youtube_comments WHERE id::text = ANY($1::text[])",
            ids,
        )
    finally:
        await close_pool()
    return {r["id"]: (r["sentiment_label"], r["detected_language"]) for r in rows}


def metrics_table(y_true, y_pred) -> tuple[float, float, list[tuple]]:
    acc = accuracy_score(y_true, y_pred)
    p, r, f, s = precision_recall_fscore_support(y_true, y_pred, labels=LABELS, zero_division=0)
    macro_f1 = sum(f) / len(f)
    return acc, macro_f1, list(zip(LABELS, p, r, f, s))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--split", choices=["train", "validation", "test"], default=None)
    parser.add_argument("--current", action="store_true", help="use the current system labels from the database")
    args = parser.parse_args()
    folder = Path(args.folder)

    manifest = {}
    with open(folder / "manifest.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            manifest[row["code"]] = row
    sheets = {a: read_sheet(folder / f"labels_{a}.xlsx") for a in ("A", "B", "C") if (folder / f"labels_{a}.xlsx").exists()}
    if len(sheets) < 2:
        raise SystemExit("Need at least two filled sheets (labels_A.xlsx, labels_B.xlsx, …).")

    codes = [c for c in manifest if not args.split or manifest[c]["split"] == args.split]

    if args.current:
        now = asyncio.run(current_labels([manifest[c]["comment_id"] for c in codes]))
        for c in codes:
            cur = now.get(manifest[c]["comment_id"])
            if cur:
                manifest[c]["system_sentiment"], manifest[c]["detected_language"] = cur[0], cur[1] or "unknown"
                manifest[c]["language_group"] = cur[1] if cur[1] in LANG_LABELS else "other"

    lines = [f"# Labelling results ({'current system' if args.current else 'system at export time'}"
             f"{', split=' + args.split if args.split else ''})", ""]
    lines.append(f"Comments in scope: {len(codes)}; annotators: {', '.join(sheets)}")
    filled = {a: sum(1 for c in codes if s.get(c, (None,))[0]) for a, s in sheets.items()}
    lines.append("Labels filled in: " + ", ".join(f"{a} {n}" for a, n in filled.items()))
    lines.append("")

    # ── agreement ────────────────────────────────────────────────────────────
    lines.append("## Agreement between annotators")
    lines.append("| Pair | Comments compared | Cohen's kappa | Meaning |")
    lines.append("|---|---|---|---|")
    for a, b in combinations(sheets, 2):
        both = [c for c in codes if (sheets[a].get(c, (None,))[0] in LABELS and sheets[b].get(c, (None,))[0] in LABELS)]
        if both:
            k = cohen_kappa_score([sheets[a][c][0] for c in both], [sheets[b][c][0] for c in both], labels=LABELS)
            lines.append(f"| {a}–{b} | {len(both)} | {k:.3f} | {kappa_meaning(k)} |")
    if len(sheets) == 3:
        complete = [[sheets[a][c][0] for a in sheets] for c in codes
                    if all(sheets[a].get(c, (None,))[0] in LABELS for a in sheets)]
        fk = fleiss_kappa(complete, LABELS)
        lines.append("")
        lines.append(f"Fleiss' kappa (all three, {len(complete)} comments): **{fk:.3f}** ({kappa_meaning(fk)})")
    lines.append("")

    # ── gold labels ──────────────────────────────────────────────────────────
    gold, no_majority = {}, 0
    for c in codes:
        g = majority([s.get(c, (None,))[0] for s in sheets.values()])
        if g:
            gold[c] = g
        elif any(s.get(c, (None,))[0] in LABELS for s in sheets.values()):
            no_majority += 1
    with open(folder / "gold.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["code", "comment_id", "language_group", "gold", "system", "split", "text"])
        for c, g in gold.items():
            m = manifest[c]
            w.writerow([c, m["comment_id"], m["language_group"], g, m["system_sentiment"], m["split"], m["text"]])
    lines.append(f"Gold labels (majority of annotators): {len(gold)}; without a majority (excluded): {no_majority}")
    lines.append("Gold distribution: " + ", ".join(f"{k} {v}" for k, v in Counter(gold.values()).most_common()))
    lines.append("")

    # ── system accuracy ──────────────────────────────────────────────────────
    scored = [c for c in gold if manifest[c]["system_sentiment"] in LABELS]
    if not scored:
        lines.append("No comments with both a gold label and a system label yet.")
    else:
        y_true = [gold[c] for c in scored]
        y_pred = [manifest[c]["system_sentiment"] for c in scored]
        acc, mf1, per_class = metrics_table(y_true, y_pred)
        lines.append("## System sentiment accuracy")
        lines.append(f"All languages ({len(scored)} comments): accuracy **{acc:.1%}**, macro-F1 **{mf1:.3f}**")
        lines.append("")
        lines.append("| Class | Precision | Recall | F1 | Comments |")
        lines.append("|---|---|---|---|---|")
        for lab, p, r, f1, s in per_class:
            lines.append(f"| {lab} | {p:.3f} | {r:.3f} | {f1:.3f} | {s} |")
        lines.append("")
        lines.append("| Language group | Comments | Accuracy | Macro-F1 |")
        lines.append("|---|---|---|---|")
        plot_confusion(y_true, y_pred, "All languages", folder / "confusion_all.png")
        for grp in ["am", "am-latn", "en", "other"]:
            sub = [c for c in scored if manifest[c]["language_group"] == grp]
            if not sub:
                continue
            gt, gp = [gold[c] for c in sub], [manifest[c]["system_sentiment"] for c in sub]
            a2, f2, _ = metrics_table(gt, gp)
            lines.append(f"| {grp} | {len(sub)} | {a2:.1%} | {f2:.3f} |")
            plot_confusion(gt, gp, f"Language group: {grp}", folder / f"confusion_{grp}.png")
        lines.append("")

    # ── language detection ───────────────────────────────────────────────────
    lang_gold = {}
    for c in codes:
        votes = [s.get(c, (None, None))[1] for s in sheets.values()]
        votes = [v for v in votes if v]
        if votes:
            lab, cnt = Counter(votes).most_common(1)[0]
            if cnt >= 2:
                lang_gold[c] = lab
    if lang_gold:
        lines.append("## Language detection")
        correct = sum(1 for c, g in lang_gold.items() if manifest[c]["detected_language"] == g)
        lines.append(f"Agreed human language labels: {len(lang_gold)}; system correct: {correct} ({correct / len(lang_gold):.1%})")
        lines.append("Human language labels: " + ", ".join(f"{k} {v}" for k, v in Counter(lang_gold.values()).most_common()))
        lines.append("")

    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nWritten: {folder / 'report.md'}, {folder / 'gold.csv'} and confusion_*.png")


if __name__ == "__main__":
    main()
