"""Export the fine-tuned BERT checkpoint to a quantized ONNX graph for Render.

Why this exists: Hugging Face changed its Spaces pricing after this project's
original deployment plan was written -- free CPU Spaces (Docker or Gradio) now
require a paid PRO subscription (see Challenges and Caveats/62). The original
"proxy BERT to a free Space" plan (caveat 58) no longer has a free Space to
proxy to.

The actual blocker caveat 58 identified was never "BERT needs a second host"
in the abstract -- it was "the full PyTorch + transformers stack plus
bert-base-uncased's fp32 weights do not fit in Render's free 512MB RAM." This
script attacks that root cause directly instead of hunting for another free
host:

  1. Export the model to ONNX with its last-layer attention weights as a
     second output (needed for explain_attention -- see bert_onnx_classifier.py).
  2. Dynamically quantize all MatMul/Gemm weights to INT8 (~4x smaller on the
     parts that dominate BERT's parameter count).
  3. Serve it with `onnxruntime` + the standalone `tokenizers` library --
     NEITHER of which depends on torch or transformers being installed at
     serving time. That is what actually removes BERT's footprint from
     Render's memory budget: not a smaller model, a much smaller RUNTIME.

Run from PROJECT/, after training:
    .venv/Scripts/python.exe -m backend.training.export_onnx
"""

from __future__ import annotations

import json
from pathlib import Path

import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from backend.models.bert_classifier import MAX_LENGTH, MODEL_DIR
from backend.models.bert_onnx_classifier import MODEL_DIR as OUTPUT_DIR

_RAW_ONNX_PATH = OUTPUT_DIR / "model.onnx"
_QUANTIZED_ONNX_PATH = OUTPUT_DIR / "model.quant.onnx"


class _ExportWrapper(torch.nn.Module):
    """Returns (logits, last_layer_attention) as plain tensors.

    torch.onnx.export needs a module whose forward returns tensors (or a
    tuple of tensors) it can trace -- not a transformers ModelOutput object,
    and not the full 12-layer attention tuple (only the last layer is ever
    used by explain_attention, so exporting all 12 would just bloat the
    graph's output for no benefit).
    """

    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask, token_type_ids):
        output = self.model(
            input_ids=input_ids,
            attention_mask=attention_mask,
            token_type_ids=token_type_ids,
            output_attentions=True,
        )
        return output.logits, output.attentions[-1]


def main() -> None:
    if not MODEL_DIR.is_dir() or not (MODEL_DIR / "config.json").exists():
        print(f"No fine-tuned model found at {MODEL_DIR}. Run train_bert first.")
        raise SystemExit(1)

    print(f"Loading fine-tuned model from {MODEL_DIR} (eager attention, for export)...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR)
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_DIR, attn_implementation="eager"
    )
    model.eval()
    wrapped = _ExportWrapper(model)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # A real, short batch of varying length -- exercises padding/attention
    # masking in the traced graph, and dynamic_axes below lets ONNX accept
    # any batch size / sequence length at inference time, not just this one.
    sample = tokenizer(
        ["This is a short example.", "Another one, a little longer than the first."],
        padding=True,
        truncation=True,
        max_length=MAX_LENGTH,
        return_tensors="pt",
    )

    print(f"Tracing and exporting to {_RAW_ONNX_PATH} ...")
    torch.onnx.export(
        wrapped,
        (sample["input_ids"], sample["attention_mask"], sample["token_type_ids"]),
        str(_RAW_ONNX_PATH),
        input_names=["input_ids", "attention_mask", "token_type_ids"],
        output_names=["logits", "last_layer_attention"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "token_type_ids": {0: "batch", 1: "seq"},
            "logits": {0: "batch"},
            "last_layer_attention": {0: "batch", 2: "seq", 3: "seq"},
        },
        opset_version=17,
        dynamo=False,  # the newer dynamo-based exporter needs `onnxscript`,
        # an extra dependency with no runtime benefit for this one-off export
        # -- the legacy TorchScript-based exporter handles a standard eager
        # BERT forward pass fine and needs nothing beyond torch itself.
    )
    raw_mb = _RAW_ONNX_PATH.stat().st_size / (1024 * 1024)
    print(f"  raw ONNX: {raw_mb:.1f} MB")

    print(f"Quantizing (dynamic INT8) -> {_QUANTIZED_ONNX_PATH} ...")
    quantize_dynamic(
        model_input=str(_RAW_ONNX_PATH),
        model_output=str(_QUANTIZED_ONNX_PATH),
        weight_type=QuantType.QUInt8,
    )
    quant_mb = _QUANTIZED_ONNX_PATH.stat().st_size / (1024 * 1024)
    print(f"  quantized ONNX: {quant_mb:.1f} MB ({quant_mb / raw_mb * 100:.0f}% of raw)")

    # The raw (unquantized) graph is an intermediate artifact only -- the
    # quantized one is what ships. Removed so the export dir doesn't carry
    # two ~400MB/~150MB files when only one is ever loaded.
    _RAW_ONNX_PATH.unlink()

    # tokenizers (the standalone Rust library, not transformers) reads this
    # file directly -- see bert_onnx_classifier.py. save_pretrained already
    # wrote it once into MODEL_DIR; copied here so bert_onnx/ is a complete,
    # self-contained artifact that can be pushed to the Hub on its own.
    tokenizer.save_pretrained(OUTPUT_DIR)
    (OUTPUT_DIR / "export_config.json").write_text(
        json.dumps({"max_length": MAX_LENGTH, "source_model_dir": str(MODEL_DIR)}, indent=2)
    )

    print(f"\nDone. {_QUANTIZED_ONNX_PATH.name} + tokenizer written to {OUTPUT_DIR}")
    print("Next: python -m backend.training.push_onnx_to_hub <your-hf-username>/support-ticket-bert-onnx")


if __name__ == "__main__":
    main()
