"""
Fine-tune a Transformer (default: distilroberta-base) for news classification.

Uses the SAME split as the baseline models (reports/transformer/splits.json),
trains on the train part, picks the best epoch on the validation part, and
never touches the test set unless --eval-test is given.

Run from the project root:

    python src/models/train_transformer.py                       # full training
    python src/models/train_transformer.py --max-train-samples 64 --epochs 1   # quick check
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import accuracy_score, f1_score
from torch.utils.data import DataLoader, Dataset
from transformers import (AutoModelForSequenceClassification, AutoTokenizer,
                          DataCollatorWithPadding, get_linear_schedule_with_warmup)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
from src.data.merge_datasets import load_dataset   # Kareem's loader (unchanged)

SPLITS_PATH = PROJECT_ROOT / "reports" / "transformer" / "splits.json"


def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


class NewsDataset(Dataset):
    """Tokenized articles + label ids. Padding is done per batch by the collator."""

    def __init__(self, df, tokenizer, max_length, label2id):
        enc = tokenizer(df["data"].tolist(), truncation=True, max_length=max_length)
        self.input_ids = enc["input_ids"]
        self.attention_mask = enc["attention_mask"]
        self.labels = [label2id[label] for label in df["labels"]]

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, i):
        return {"input_ids": self.input_ids[i],
                "attention_mask": self.attention_mask[i],
                "labels": self.labels[i]}


def evaluate(model, loader, device, use_fp16):
    model.eval()
    loss_sum, preds, labels = 0.0, [], []
    with torch.no_grad():
        for batch in loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            with torch.autocast(device_type=device.type, dtype=torch.float16,
                                enabled=use_fp16):
                out = model(**batch)
            loss_sum += out.loss.item() * len(batch["labels"])
            preds.extend(out.logits.argmax(dim=-1).cpu().tolist())
            labels.extend(batch["labels"].cpu().tolist())
    return {"loss": loss_sum / len(labels),
            "acc": accuracy_score(labels, preds),
            "macro_f1": f1_score(labels, preds, average="macro")}


def parse_args():
    p = argparse.ArgumentParser(description="Fine-tune a Transformer classifier.")
    p.add_argument("--model-name", default="distilroberta-base")
    p.add_argument("--max-length", type=int, default=512)
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--lr", type=float, default=3e-5)
    p.add_argument("--warmup-ratio", type=float, default=0.1)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-train-samples", type=int, default=None,
                   help="use only N training articles (quick check)")
    p.add_argument("--output-dir", default=None)
    p.add_argument("--eval-test", action="store_true",
                   help="also evaluate the best checkpoint on the test set")
    return p.parse_args()


def main():
    args = parse_args()
    set_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_fp16 = device.type == "cuda"

    # ---- output folder (never the folder of the already-evaluated model) ----
    safe_name = args.model_name.replace("/", "_")
    suffix = "_smoke_test" if args.max_train_samples else "_rerun"
    out_dir = (Path(args.output_dir) if args.output_dir
               else PROJECT_ROOT / "models" / "transformer" / (safe_name + suffix))
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---- data + the saved split ----
    data = load_dataset()
    with open(SPLITS_PATH, encoding="utf-8") as f:
        splits = json.load(f)
    label2id = splits["label2id"]
    id2label = {i: label for label, i in label2id.items()}

    train_df = data.loc[splits["train_idx"]]
    if args.max_train_samples:
        train_df = train_df.sample(n=args.max_train_samples, random_state=args.seed)
    val_df = data.loc[splits["val_idx"]]

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)
    train_ds = NewsDataset(train_df, tokenizer, args.max_length, label2id)
    val_ds = NewsDataset(val_df, tokenizer, args.max_length, label2id)

    collator = DataCollatorWithPadding(tokenizer=tokenizer)
    g = torch.Generator().manual_seed(args.seed)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              collate_fn=collator, generator=g)
    val_loader = DataLoader(val_ds, batch_size=16, shuffle=False, collate_fn=collator)

    print(f"Model: {args.model_name} | device: {device} | max_length: {args.max_length}")
    print(f"Train: {len(train_ds)} | Validation: {len(val_ds)} | Output: {out_dir}")

    # ---- model, optimizer, schedule ----
    set_seed(args.seed)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.model_name, num_labels=len(label2id),
        id2label=id2label, label2id=label2id).to(device)

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    total_steps = args.epochs * len(train_loader)
    scheduler = get_linear_schedule_with_warmup(
        optimizer, int(args.warmup_ratio * total_steps), total_steps)
    scaler = torch.amp.GradScaler("cuda", enabled=use_fp16)

    # ---- training loop ----
    history, best_f1, best_epoch = [], -1.0, 0
    start = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, running = time.time(), []
        for step, batch in enumerate(train_loader, start=1):
            batch = {k: v.to(device) for k, v in batch.items()}
            optimizer.zero_grad()
            with torch.autocast(device_type=device.type, dtype=torch.float16,
                                enabled=use_fp16):
                loss = model(**batch).loss
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            running.append(loss.item())
            if step % 50 == 0:
                print(f"  epoch {epoch} step {step}/{len(train_loader)} "
                      f"| loss {np.mean(running[-50:]):.4f}", flush=True)

        val = evaluate(model, val_loader, device, use_fp16)
        history.append({"epoch": epoch, "train_loss": float(np.mean(running)),
                        "val_loss": val["loss"], "val_acc": val["acc"],
                        "val_macro_f1": val["macro_f1"],
                        "minutes": (time.time() - t0) / 60})
        print(f"EPOCH {epoch}: train_loss {np.mean(running):.4f} | "
              f"val_loss {val['loss']:.4f} | val_acc {val['acc']:.4f} | "
              f"val_macro_f1 {val['macro_f1']:.4f}", flush=True)

        if val["macro_f1"] > best_f1:                 # keep the best epoch only
            best_f1, best_epoch = val["macro_f1"], epoch
            model.save_pretrained(out_dir)
            tokenizer.save_pretrained(out_dir)

    pd.DataFrame(history).to_csv(out_dir / "training_history.csv", index=False)
    with open(out_dir / "training_config.json", "w", encoding="utf-8") as f:
        json.dump({"model_name": args.model_name, "max_length": args.max_length,
                   "batch_size": args.batch_size, "epochs": args.epochs,
                   "lr": args.lr, "seed": args.seed, "best_epoch": best_epoch,
                   "best_val_macro_f1": best_f1, "label2id": label2id,
                   "n_train": len(train_ds)}, f, indent=2)

    print(f"\nDone in {(time.time() - start) / 60:.1f} min | best epoch: {best_epoch} "
          f"| best val macro-F1: {best_f1:.4f}")
    print("Best checkpoint saved in:", out_dir)

    # ---- optional: test set (only when explicitly asked) ----
    if args.eval_test:
        best = AutoModelForSequenceClassification.from_pretrained(out_dir).to(device)
        test_ds = NewsDataset(data.loc[splits["test_idx"]], tokenizer,
                              args.max_length, label2id)
        test_loader = DataLoader(test_ds, batch_size=16, shuffle=False,
                                 collate_fn=collator)
        res = evaluate(best, test_loader, device, use_fp16)
        print(f"TEST accuracy {res['acc']:.4f} | TEST macro-F1 {res['macro_f1']:.4f}")


if __name__ == "__main__":
    main()