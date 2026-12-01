"""Fine-tune bert-base-uncased on SST-2 for binary sentiment classification.

Implements the training configuration from the PRD (section 7.1):
  - Base model: bert-base-uncased (110M params, HuggingFace)
  - Optimizer: AdamW, lr=2e-5, weight_decay=0.01
  - Warmup: 10% of total steps
  - Batch size: 32, max sequence length: 64 (see note below)
  - Loss: cross-entropy (handled internally by the model when `labels` is passed)

Deviations from the PRD, and why, are logged in:
  Challenges and Caveats/02-no-usable-gpu-cpu-training.md
  Challenges and Caveats/53-training-data-subsampled-for-cpu-time-budget.md
  Challenges and Caveats/59-full-spec-retrain-on-cpu.md

  1. max_length=64 instead of 128: SST-2 sentences average 13 tokens; a
     benchmark showed real max token length well under 64. 128 would be mostly
     padding with no benefit -- kept even in the full-spec retrain below,
     since it changes zero training examples, only padding waste.
  2. Dynamic padding (pad to the longest row IN EACH BATCH, not to a fixed
     length) via DataCollatorWithPadding -- the single biggest CPU speedup.

  Caveat 53 originally cut this to a 20,000-row subsample / 1 epoch to fit a
  same-night deadline (measured: 70.4 min for that run). With the deadline
  lifted, this now runs the PRD's exact spec -- the full 67,349-row training
  set for 3 epochs -- measured at ~12 hours on this machine's 6-core/12-thread
  CPU. See caveat 59 for the timing math and why it's run unattended overnight
  instead of cut down again.

This script is designed to run unattended in the background: it prints
progress, evaluates on the real validation set after every epoch, and writes
a JSON training log plus the final metrics report that the FastAPI /metrics
endpoint and the evaluation report page read from.
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path

import torch
from torch.optim import AdamW
from torch.utils.data import DataLoader
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    get_linear_schedule_with_warmup,
)

from backend.data.data_loader import (
    LABEL_NAMES,
    get_train_texts_and_labels,
    get_validation_texts_and_labels,
)

# ---------------------------------------------------------------------------
# Configuration -- every tunable in one place, matching PRD section 7.1
# ---------------------------------------------------------------------------
MODEL_NAME = "bert-base-uncased"
MAX_LENGTH = 64            # see deviation note 1 above
BATCH_SIZE = 32
EPOCHS = 3                 # PRD section 7.1 spec, restored -- see caveat 59
LEARNING_RATE = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_RATIO = 0.10
TRAIN_SUBSAMPLE_SIZE = 67_349   # full training set, PRD spec -- see caveat 59
SEED = 42
LOG_EVERY_N_STEPS = 25

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "saved_models" / "bert"
TRAINING_LOG_PATH = OUTPUT_DIR / "training_log.json"
METRICS_PATH = OUTPUT_DIR.parent / "metrics_report.json"


def stratified_subsample(texts, labels, n, seed):
    """Pick n examples while preserving the original class ratio exactly.

    A plain random sample of a 67k-row, 44/56-balanced set would land close
    to 44/56 too, but "close" is not good enough for a number that ends up in
    a report. Sampling within each class separately guarantees the ratio is
    preserved to within rounding, and keeps the subsample reproducible.
    """
    rng = random.Random(seed)
    by_label: dict[int, list[int]] = {}
    for idx, label in enumerate(labels):
        by_label.setdefault(label, []).append(idx)

    total = len(labels)
    picked_indices = []
    for label, indices in by_label.items():
        share = round(n * len(indices) / total)
        picked_indices.extend(rng.sample(indices, min(share, len(indices))))
    rng.shuffle(picked_indices)

    sub_texts = [texts[i] for i in picked_indices]
    sub_labels = [labels[i] for i in picked_indices]
    return sub_texts, sub_labels


class SST2TorchDataset(torch.utils.data.Dataset):
    """Wraps tokenized text so PyTorch's DataLoader can batch it.

    Tokenizing happens once up front in __init__, not per __getitem__ call,
    so the dataset is not re-tokenizing the same sentence every epoch.
    """

    def __init__(self, texts, labels, tokenizer, max_length):
        self.encodings = tokenizer(texts, truncation=True, max_length=max_length)
        self.labels = labels

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        item = {k: v[idx] for k, v in self.encodings.items()}
        item["labels"] = self.labels[idx]
        return item


@torch.no_grad()
def evaluate(model, loader, device):
    """Run the model over a loader with no gradient tracking and return metrics.

    Precision/recall/F1 are computed by hand here (no sklearn dependency) so
    this file can report its own progress standalone during training.
    """
    model.eval()
    tp = tn = fp = fn = 0
    total_loss = 0.0
    n_batches = 0

    for batch in loader:
        batch = {k: v.to(device) for k, v in batch.items()}
        out = model(**batch)
        total_loss += out.loss.item()
        n_batches += 1
        preds = out.logits.argmax(dim=-1)
        labels = batch["labels"]
        tp += ((preds == 1) & (labels == 1)).sum().item()
        tn += ((preds == 0) & (labels == 0)).sum().item()
        fp += ((preds == 1) & (labels == 0)).sum().item()
        fn += ((preds == 0) & (labels == 1)).sum().item()

    accuracy = (tp + tn) / max(tp + tn + fp + fn, 1)
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 2 * precision * recall / max(precision + recall, 1e-9)
    model.train()
    return {
        "loss": round(total_loss / max(n_batches, 1), 4),
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
    }


def main():
    start_time = time.time()
    torch.manual_seed(SEED)
    random.seed(SEED)
    torch.set_num_threads(12)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_events = []

    def log(msg):
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        log_events.append(line)
        TRAINING_LOG_PATH.write_text(json.dumps({"events": log_events}, indent=2))

    log(f"Loading tokenizer and model: {MODEL_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2)
    device = torch.device("cpu")
    model.to(device)

    log("Loading SST-2 dataset")
    train_texts, train_labels = get_train_texts_and_labels()
    val_texts, val_labels = get_validation_texts_and_labels()

    log(f"Stratified subsampling {TRAIN_SUBSAMPLE_SIZE} of {len(train_texts)} train rows")
    train_texts, train_labels = stratified_subsample(
        train_texts, train_labels, TRAIN_SUBSAMPLE_SIZE, SEED
    )
    from collections import Counter

    log(f"Subsample class balance: {dict(sorted(Counter(train_labels).items()))}")

    train_ds = SST2TorchDataset(train_texts, train_labels, tokenizer, MAX_LENGTH)
    val_ds = SST2TorchDataset(val_texts, val_labels, tokenizer, MAX_LENGTH)
    collator = DataCollatorWithPadding(tokenizer=tokenizer)

    train_loader = DataLoader(
        train_ds, batch_size=BATCH_SIZE, shuffle=True, collate_fn=collator
    )
    val_loader = DataLoader(
        val_ds, batch_size=BATCH_SIZE, shuffle=False, collate_fn=collator
    )

    total_steps = len(train_loader) * EPOCHS
    warmup_steps = int(total_steps * WARMUP_RATIO)
    optimizer = AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    scheduler = get_linear_schedule_with_warmup(
        optimizer, num_warmup_steps=warmup_steps, num_training_steps=total_steps
    )

    log(
        f"Config: epochs={EPOCHS} batch_size={BATCH_SIZE} max_length={MAX_LENGTH} "
        f"lr={LEARNING_RATE} warmup_steps={warmup_steps} total_steps={total_steps}"
    )

    global_step = 0
    history = []
    for epoch in range(1, EPOCHS + 1):
        epoch_start = time.time()
        model.train()
        running_loss = 0.0
        for step, batch in enumerate(train_loader, start=1):
            batch = {k: v.to(device) for k, v in batch.items()}
            optimizer.zero_grad()
            out = model(**batch)
            out.loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            scheduler.step()

            running_loss += out.loss.item()
            global_step += 1
            if global_step % LOG_EVERY_N_STEPS == 0:
                avg_loss = running_loss / step
                elapsed = time.time() - epoch_start
                pct = 100 * step / len(train_loader)
                log(
                    f"epoch {epoch}/{EPOCHS} step {step}/{len(train_loader)} "
                    f"({pct:.0f}%) avg_loss={avg_loss:.4f} elapsed={elapsed/60:.1f}min"
                )

        val_metrics = evaluate(model, val_loader, device)
        epoch_minutes = (time.time() - epoch_start) / 60
        log(f"epoch {epoch} done in {epoch_minutes:.1f} min. val_metrics={val_metrics}")
        history.append({"epoch": epoch, "minutes": round(epoch_minutes, 1), **val_metrics})

        # Checkpoint after every epoch, not just at the end: this run takes
        # ~4 hours/epoch unattended, so a crash or interrupt after epoch 2
        # should not cost epoch 1 and 2's work too. Overwritten each epoch,
        # so disk use stays at one checkpoint, not one per epoch.
        checkpoint_dir = OUTPUT_DIR.parent / "bert_checkpoint"
        log(f"Checkpointing epoch {epoch} to {checkpoint_dir}")
        model.save_pretrained(checkpoint_dir)
        tokenizer.save_pretrained(checkpoint_dir)

    log(f"Saving final model + tokenizer to {OUTPUT_DIR}")
    model.save_pretrained(OUTPUT_DIR)
    tokenizer.save_pretrained(OUTPUT_DIR)

    final_metrics = history[-1]
    total_minutes = (time.time() - start_time) / 60
    report = {
        "model": "bert",
        "base_model": MODEL_NAME,
        "accuracy": final_metrics["accuracy"],
        "f1_score": final_metrics["f1_score"],
        "precision": final_metrics["precision"],
        "recall": final_metrics["recall"],
        "evaluation_set": "GLUE SST-2 dev split (872 examples)",
        "training_config": {
            "epochs": EPOCHS,
            "batch_size": BATCH_SIZE,
            "max_length": MAX_LENGTH,
            "learning_rate": LEARNING_RATE,
            "weight_decay": WEIGHT_DECAY,
            "warmup_ratio": WARMUP_RATIO,
            "train_examples": TRAIN_SUBSAMPLE_SIZE,
            "optimizer": "AdamW",
            "device": "cpu",
        },
        "history_by_epoch": history,
        "total_training_minutes": round(total_minutes, 1),
        "label_names": LABEL_NAMES,
    }
    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if METRICS_PATH.exists():
        existing = json.loads(METRICS_PATH.read_text())
    existing["bert"] = report
    METRICS_PATH.write_text(json.dumps(existing, indent=2))

    log(f"DONE in {total_minutes:.1f} minutes. Final: {final_metrics}")
    log(f"Report written to {METRICS_PATH}")


if __name__ == "__main__":
    main()
