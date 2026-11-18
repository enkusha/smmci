"""
Compare the original and the fine-tuned Amharic sentiment model on the SAME
labelled comments (gold.csv from scripts/score_labels.py).

Comments are routed exactly like the system does (sentiment.py):
  detected language am / am-latn, or any Ge'ez character -> Amharic model
  everything else                                          -> English model
Three set-ups are compared:
  old-cleaning original models, emoji removed by the old preprocessing (the system before)
  original     Amharic model = original AfroXLMR, emoji kept
  fine-tuned   Amharic model = fine-tuned AfroXLMR, same routing
  fine-tuned+  fine-tuned model also for all non-English comments
               (Afaan Oromo, emoji-only, other languages)
The set-up is chosen on the VALIDATION split; the TEST split is reported for
all set-ups so that nothing is hidden.

Usage:
  python -m scripts.evaluate_sentiment --gold labelling/scored/gold.csv --model models/afroxlmr-smmci
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import torch
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from app.services.analysis_pipeline.preprocessing import clean_text, preprocess_for_analysis
from scripts.finetune_sentiment import BASE_MODEL, device

ENGLISH_MODEL = "cardiffnlp/twitter-roberta-base-sentiment-latest"
LABELS = ["positive", "neutral", "negative"]
GROUPS = ["en", "am", "am-latn", "other"]


def has_geez(text: str) -> bool:
    return any("ሀ" <= c <= "፿" for c in text)


class Classifier:
    def __init__(self, name: str, dev):
        self.tok = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForSequenceClassification.from_pretrained(name).to(dev).eval()
        self.id2label = {int(k): v.lower() for k, v in self.model.config.id2label.items()}
        self.dev = dev

    @torch.no_grad()
    def __call__(self, texts: list[str]) -> list[str]:
        out = []
        for i in range(0, len(texts), 32):
            enc = self.tok(texts[i:i + 32], truncation=True, max_length=128, padding=True, return_tensors="pt").to(self.dev)
            out.extend(self.id2label[j] for j in self.model(**enc).logits.argmax(-1).tolist())
        return out


def scores(gold, pred) -> dict:
    return {"n": len(gold), "accuracy": accuracy_score(gold, pred) if gold else float("nan"),
            "macro_f1": f1_score(gold, pred, labels=LABELS, average="macro", zero_division=0) if gold else float("nan")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", default="labelling/scored/gold.csv")
    ap.add_argument("--model", default="models/afroxlmr-smmci")
    ap.add_argument("--out", default=None, help="write results JSON here (default: <model>/evaluation.json)")
    args = ap.parse_args()
    dev = device()

    rows = [r for r in csv.DictReader(open(args.gold, encoding="utf-8")) if r["gold"] in LABELS]
    # Same cleaning as the fixed system: URLs and @handles removed, emoji and case kept.
    texts = [clean_text(r["text"]) or r["text"] for r in rows]
    old_texts = [preprocess_for_analysis(r["text"]) for r in rows]  # old cleaning: emoji removed
    to_amharic = [r["language_group"] in ("am", "am-latn") or has_geez(r["text"]) for r in rows]
    non_english = [r["language_group"] != "en" for r in rows]

    print("loading models …")
    en_clf, orig_clf = Classifier(ENGLISH_MODEL, dev), Classifier(BASE_MODEL, dev)
    en, orig = en_clf(texts), orig_clf(texts)
    # Old cleaning: empty text (emoji only) gets no model call and stays neutral, as in the system.
    old_en = [p if t.strip() else "neutral" for p, t in zip(en_clf(old_texts), old_texts)]
    old_orig = [p if t.strip() else "neutral" for p, t in zip(orig_clf(old_texts), old_texts)]
    ft = Classifier(args.model, dev)(texts)

    setups = {
        "old-cleaning": [o if a else e for o, e, a in zip(old_orig, old_en, to_amharic)],
        "original": [o if a else e for o, e, a in zip(orig, en, to_amharic)],
        "fine-tuned": [f if a else e for f, e, a in zip(ft, en, to_amharic)],
        "fine-tuned+": [f if (a or n) else e for f, e, a, n in zip(ft, en, to_amharic, non_english)],
    }
    results = {}
    for split in ("validation", "test"):
        idx = [i for i, r in enumerate(rows) if r["split"] == split]
        results[split] = {}
        for name, pred in setups.items():
            res = {"all": scores([rows[i]["gold"] for i in idx], [pred[i] for i in idx])}
            for g in GROUPS:
                gi = [i for i in idx if rows[i]["language_group"] == g]
                res[g] = scores([rows[i]["gold"] for i in gi], [pred[i] for i in gi])
            res["confusion"] = confusion_matrix([rows[i]["gold"] for i in idx], [pred[i] for i in idx], labels=LABELS).tolist()
            results[split][name] = res

    chosen = max([k for k in setups if k != "old-cleaning"], key=lambda s: results["validation"][s]["all"]["macro_f1"])
    results["chosen_on_validation"] = chosen
    out = Path(args.out or Path(args.model) / "evaluation.json")
    out.write_text(json.dumps(results, indent=2))

    for split in ("validation", "test"):
        print(f"\n== {split} ==")
        print(f"{'set-up':12} {'all acc':>8} {'macroF1':>8} | " + " | ".join(f"{g:>8} acc" for g in GROUPS))
        for name in setups:
            r = results[split][name]
            print(f"{name:12} {r['all']['accuracy']:8.1%} {r['all']['macro_f1']:8.3f} | "
                  + " | ".join(f"{r[g]['accuracy']:8.1%} n={r[g]['n']:<3}" for g in GROUPS))
    print(f"\nChosen on validation: {chosen}. Results written to {out}")


if __name__ == "__main__":
    main()
