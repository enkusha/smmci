"""
Fine-tune the Amharic sentiment model on the team's labelled comments.

Base model: Davlan/afrisenti-twitter-sentiment-afroxlmr-large (XLM-R large,
24 layers, labels 0=positive 1=neutral 2=negative), the model the system uses
for Amharic and Romanized Amharic.

Data: gold.csv written by scripts/score_labels.py (majority label of the three
annotators) with the train / validation / test split fixed at export time.
  - train       -> weights are updated
  - validation  -> chooses the best epoch (early stopping)
  - test        -> NOT used here; scripts/evaluate_sentiment.py reports it once

With only ~1,000 examples the word embeddings and the lower layers are frozen
and only the top layers and the classifier are trained (less memory, less
over-fitting). The classes are very unbalanced (77% positive), so the loss is
weighted by inverse square-root class frequency.

Usage (backend virtualenv, ~15-30 minutes on an Apple M2 / a free Colab GPU):
  python -m scripts.finetune_sentiment --gold labelling/scored/gold.csv --out models/afroxlmr-smmci
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import accuracy_score, f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

BASE_MODEL = "Davlan/afrisenti-twitter-sentiment-afroxlmr-large"
LABELS = ["positive", "neutral", "negative"]  # same order as the base model
LABEL_ID = {l: i for i, l in enumerate(LABELS)}


def load_split(path: Path, split: str) -> list[tuple[str, int, str]]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["split"] == split and r["gold"] in LABEL_ID and r["text"].strip():
                rows.append((r["text"].strip(), LABEL_ID[r["gold"]], r["language_group"]))
    return rows


def device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


@torch.no_grad()
def predict(model, tok, texts: list[str], dev, max_len: int, batch: int = 32) -> list[int]:
    model.eval()
    out = []
    for i in range(0, len(texts), batch):
        enc = tok(texts[i:i + batch], truncation=True, max_length=max_len, padding=True, return_tensors="pt").to(dev)
        out.extend(model(**enc).logits.argmax(-1).tolist())
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", default="labelling/scored/gold.csv")
    ap.add_argument("--out", default="models/afroxlmr-smmci")
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--max-len", type=int, default=128)
    ap.add_argument("--train-layers", type=int, default=8, help="top encoder layers to train (of 24)")
    ap.add_argument("--patience", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    dev = device()
    train = load_split(Path(args.gold), "train")
    val = load_split(Path(args.gold), "validation")
    print(f"device {dev}; train {len(train)} {dict(Counter(LABELS[y] for _, y, _ in train))}; validation {len(val)}")

    tok = AutoTokenizer.from_pretrained(BASE_MODEL)
    # "eager" attention: the fast attention kernel does not support dropout on Apple GPUs.
    model = AutoModelForSequenceClassification.from_pretrained(BASE_MODEL, attn_implementation="eager")
    n_layers = model.config.num_hidden_layers
    for p in model.parameters():
        p.requires_grad = False
    for layer in model.roberta.encoder.layer[n_layers - args.train_layers:]:
        for p in layer.parameters():
            p.requires_grad = True
    for p in model.classifier.parameters():
        p.requires_grad = True
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"trainable parameters: {trainable / 1e6:.0f}M of {sum(p.numel() for p in model.parameters()) / 1e6:.0f}M")
    model.to(dev)

    counts = Counter(y for _, y, _ in train)
    w = torch.tensor([1 / math.sqrt(counts[i]) for i in range(3)], dtype=torch.float)
    w = (w / w.sum() * 3).to(dev)
    loss_fn = torch.nn.CrossEntropyLoss(weight=w)
    print("class weights:", [round(x, 2) for x in w.tolist()])

    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.01)
    steps = math.ceil(len(train) / args.batch) * args.epochs
    sched = get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)

    vx, vy = [t for t, _, _ in val], [y for _, y, _ in val]
    base_pred = predict(model, tok, vx, dev, args.max_len)
    best = {"epoch": 0, "macro_f1": f1_score(vy, base_pred, average="macro"), "accuracy": accuracy_score(vy, base_pred)}
    print(f"epoch 0 (original model): validation accuracy {best['accuracy']:.3f}, macro-F1 {best['macro_f1']:.3f}")
    history = [dict(best)]
    out = Path(args.out)
    bad = 0
    for epoch in range(1, args.epochs + 1):
        model.train()
        random.shuffle(train)
        t0, total = time.time(), 0.0
        for i in range(0, len(train), args.batch):
            chunk = train[i:i + args.batch]
            enc = tok([t for t, _, _ in chunk], truncation=True, max_length=args.max_len, padding=True, return_tensors="pt").to(dev)
            y = torch.tensor([y for _, y, _ in chunk], device=dev)
            loss = loss_fn(model(**enc).logits, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step(); opt.zero_grad()
            total += loss.item() * len(chunk)
        pred = predict(model, tok, vx, dev, args.max_len)
        res = {"epoch": epoch, "train_loss": total / len(train), "accuracy": accuracy_score(vy, pred),
               "macro_f1": f1_score(vy, pred, average="macro"), "seconds": round(time.time() - t0)}
        history.append(res)
        print(f"epoch {epoch}: loss {res['train_loss']:.3f}, validation accuracy {res['accuracy']:.3f}, "
              f"macro-F1 {res['macro_f1']:.3f} ({res['seconds']} s)")
        if res["macro_f1"] > best["macro_f1"]:
            best, bad = res, 0
            out.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(out)
            tok.save_pretrained(out)
            print(f"  saved (best so far) -> {out}")
        else:
            bad += 1
            if bad >= args.patience:
                print("  no improvement; stopping early")
                break

    info = {"base_model": BASE_MODEL, "args": vars(args), "best": best, "history": history,
            "train_size": len(train), "validation_size": len(val)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "training_info.json").write_text(json.dumps(info, indent=2))
    if best["epoch"] == 0:
        print("Fine-tuning did not beat the original model on validation; no model saved.")
    else:
        print(f"Best epoch {best['epoch']}: validation macro-F1 {best['macro_f1']:.3f}. Model in {out}")


if __name__ == "__main__":
    main()
