"""GPU retrain of bert-base-uncased on SST-2, for Google Colab's free T4 runtime.

Paste this into a Colab cell (after installing deps and running huggingface_hub's
notebook_login() -- see PROJECT/notebooks/COLAB_STEPS.md). It mirrors
backend/training/train_bert.py's exact hyperparameters (PRD section 7.1: full
67,349-row train split, 3 epochs, batch_size=32, max_length=64, lr=2e-5,
AdamW, 10% warmup) so results are directly comparable to the CPU run -- the
only real difference is device="cuda" instead of "cpu", and no
torch.set_num_threads() call (irrelevant on GPU).

Then exports to quantized ONNX (mirrors backend/training/export_onnx.py) and
pushes it straight to the Hugging Face Hub repo the live Render deployment
already reads from (mirrors backend/training/push_onnx_to_hub.py) -- so
finishing this cell is enough to make new weights available for redeploy,
with no large file ever needing to come back down to the local machine.
"""

import json
import random
import time
from collections import Counter
from pathlib import Path

import torch
from datasets import load_dataset
from huggingface_hub import HfApi
from onnxruntime.quantization import QuantType, quantize_dynamic
from torch.optim import AdamW
from torch.utils.data import DataLoader
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    get_linear_schedule_with_warmup,
)

# --- Config: identical to backend/training/train_bert.py ---
MODEL_NAME = "bert-base-uncased"
MAX_LENGTH = 64
BATCH_SIZE = 32
EPOCHS = 3
LEARNING_RATE = 2e-5
WEIGHT_DECAY = 0.01
WARMUP_RATIO = 0.10
SEED = 42
LABEL_NAMES = ["Negative", "Positive"]

# Where the live Render deployment currently reads BERT's ONNX weights from
# (confirmed from the service's own BERT_ONNX_REPO_ID env var) -- pushing
# here means no Render config change is needed, just a redeploy.
HUB_REPO_ID = "Soul-Eclipse/support-ticket-bert-onnx"

OUT_DIR = Path("/content/bert_out")
ONNX_DIR = Path("/content/bert_onnx_out")


def get_split(split):
    ds = load_dataset("nyu-mll/glue", "sst2")[split]
    return list(ds["sentence"]), list(ds["label"])


class SST2TorchDataset(torch.utils.data.Dataset):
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
    assert torch.cuda.is_available(), "No GPU visible -- check Runtime > Change runtime type > T4 GPU"
    device = torch.device("cuda")
    print(f"Using device: {torch.cuda.get_device_name(0)}")

    start_time = time.time()
    torch.manual_seed(SEED)
    random.seed(SEED)

    print(f"Loading tokenizer and model: {MODEL_NAME}")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2)
    model.to(device)

    print("Loading SST-2 dataset (full train split, 67,349 rows)")
    train_texts, train_labels = get_split("train")
    val_texts, val_labels = get_split("validation")
    print(f"train: {len(train_texts)} rows, class balance {dict(sorted(Counter(train_labels).items()))}")

    train_ds = SST2TorchDataset(train_texts, train_labels, tokenizer, MAX_LENGTH)
    val_ds = SST2TorchDataset(val_texts, val_labels, tokenizer, MAX_LENGTH)
    collator = DataCollatorWithPadding(tokenizer=tokenizer)

    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True, collate_fn=collator)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False, collate_fn=collator)

    total_steps = len(train_loader) * EPOCHS
    warmup_steps = int(total_steps * WARMUP_RATIO)
    optimizer = AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=warmup_steps, num_training_steps=total_steps)

    print(f"Config: epochs={EPOCHS} batch_size={BATCH_SIZE} max_length={MAX_LENGTH} lr={LEARNING_RATE} total_steps={total_steps}")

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
            if step % 100 == 0:
                print(f"  epoch {epoch}/{EPOCHS} step {step}/{len(train_loader)} avg_loss={running_loss/step:.4f}")

        val_metrics = evaluate(model, val_loader, device)
        epoch_minutes = (time.time() - epoch_start) / 60
        print(f"epoch {epoch} done in {epoch_minutes:.2f} min. val_metrics={val_metrics}")
        history.append({"epoch": epoch, "minutes": round(epoch_minutes, 2), **val_metrics})

    print(f"Saving model + tokenizer to {OUT_DIR}")
    model.save_pretrained(OUT_DIR)
    tokenizer.save_pretrained(OUT_DIR)

    final_metrics = history[-1]
    total_minutes = (time.time() - start_time) / 60
    print("\n" + "=" * 70)
    print("FINAL METRICS -- copy this whole block back to Claude")
    print("=" * 70)
    print(json.dumps({
        "model": "bert",
        "base_model": MODEL_NAME,
        "accuracy": final_metrics["accuracy"],
        "f1_score": final_metrics["f1_score"],
        "precision": final_metrics["precision"],
        "recall": final_metrics["recall"],
        "evaluation_set": "GLUE SST-2 dev split (872 examples)",
        "training_config": {
            "epochs": EPOCHS, "batch_size": BATCH_SIZE, "max_length": MAX_LENGTH,
            "learning_rate": LEARNING_RATE, "weight_decay": WEIGHT_DECAY,
            "warmup_ratio": WARMUP_RATIO, "train_examples": len(train_texts),
            "optimizer": "AdamW", "device": "cuda (Colab T4)",
        },
        "history_by_epoch": history,
        "total_training_minutes": round(total_minutes, 2),
        "label_names": LABEL_NAMES,
    }, indent=2))
    print("=" * 70)

    # --- Export to quantized ONNX (mirrors backend/training/export_onnx.py) ---
    print(f"\nExporting to ONNX...")
    eval_model = AutoModelForSequenceClassification.from_pretrained(OUT_DIR, attn_implementation="eager")
    eval_model.eval()

    class ExportWrapper(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.model = m

        def forward(self, input_ids, attention_mask, token_type_ids):
            out = self.model(input_ids=input_ids, attention_mask=attention_mask,
                              token_type_ids=token_type_ids, output_attentions=True)
            return out.logits, out.attentions[-1]

    wrapped = ExportWrapper(eval_model)
    ONNX_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = ONNX_DIR / "model.onnx"
    quant_path = ONNX_DIR / "model.quant.onnx"

    sample = tokenizer(
        ["This is a short example.", "Another one, a little longer than the first."],
        padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt",
    )
    torch.onnx.export(
        wrapped,
        (sample["input_ids"], sample["attention_mask"], sample["token_type_ids"]),
        str(raw_path),
        input_names=["input_ids", "attention_mask", "token_type_ids"],
        output_names=["logits", "last_layer_attention"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"}, "attention_mask": {0: "batch", 1: "seq"},
            "token_type_ids": {0: "batch", 1: "seq"}, "logits": {0: "batch"},
            "last_layer_attention": {0: "batch", 2: "seq", 3: "seq"},
        },
        opset_version=17, dynamo=False,
    )
    print(f"  raw ONNX: {raw_path.stat().st_size / 1e6:.1f} MB")

    quantize_dynamic(model_input=str(raw_path), model_output=str(quant_path), weight_type=QuantType.QUInt8)
    print(f"  quantized ONNX: {quant_path.stat().st_size / 1e6:.1f} MB")
    raw_path.unlink()
    tokenizer.save_pretrained(ONNX_DIR)
    (ONNX_DIR / "export_config.json").write_text(json.dumps({"max_length": MAX_LENGTH}))

    # --- Push straight to the Hub the live deployment reads from ---
    print(f"\nPushing to Hugging Face Hub: {HUB_REPO_ID}")
    api = HfApi()
    api.create_repo(HUB_REPO_ID, repo_type="model", exist_ok=True)
    api.upload_folder(folder_path=str(ONNX_DIR), repo_id=HUB_REPO_ID, repo_type="model")
    print(f"Done. Live at https://huggingface.co/{HUB_REPO_ID}")
    print("\nAll done -- tell Claude you're finished and paste the FINAL METRICS block above.")


if __name__ == "__main__":
    main()
