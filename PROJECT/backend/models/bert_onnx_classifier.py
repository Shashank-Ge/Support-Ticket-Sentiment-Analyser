"""Lightweight serving wrapper around the quantized ONNX export of BERT.

This exists for one reason: Hugging Face's pricing changed after this
project's original deployment plan (caveat 58 — proxy BERT to a free HF
Space) was written, and free CPU Spaces no longer exist (see Challenges and
Caveats/62). Rather than hunt for another free host, this attacks caveat
58's actual root cause: torch + transformers + bert-base-uncased's fp32
weights do not fit in Render's free 512MB RAM.

`onnxruntime` + the standalone `tokenizers` library (NOT `transformers`, and
NOT `torch`) implement exactly the same `.predict` / `.predict_batch` /
`.predict_proba` / `.explain_attention` interface as `BERTClassifier`, so
`model_registry.py` and every router are unchanged — they ask for "bert" and
get back something that answers identically either way, just from a process
with a dramatically smaller memory footprint.

Produced by `backend/training/export_onnx.py`; fetched from a Hugging Face
Hub model repo at startup via `backend/training/push_onnx_to_hub.py` (same
"too big for git" pattern as caveat 56 — the ~105MB quantized file is still
over GitHub's 100MB per-file limit).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from backend.labels import label_to_name
from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError

MODEL_DIR = Path(__file__).resolve().parent.parent / "saved_models" / "bert_onnx"

_WEIGHTS_FILENAME = "model.quant.onnx"
_TOKENIZER_FILENAME = "tokenizer.json"
_DEFAULT_MAX_LENGTH = 64


class BERTOnnxClassifier:
    """Same public interface as BERTClassifier, served via onnxruntime instead of torch.

    Thread safety: onnxruntime's InferenceSession.run() is safe to call from
    multiple threads concurrently (the documented, intended usage pattern for
    serving) — no lock needed, same reasoning as BERTClassifier's eval-mode
    PyTorch module.
    """

    name = "bert"

    def __init__(self, model_dir: Path | str | None = None, repo_id: str | None = None) -> None:
        """Load from a local directory, or download once from a HF Hub repo.

        Mirrors BERTClassifier's local-first-then-Hub resolution (Caveat 56):
        `model_dir` is used directly if it already has both artifacts; `repo_id`
        is used otherwise, downloading via `huggingface_hub.snapshot_download`
        (no auth needed for a public repo, cached under the host's HF cache
        directory so a restart on the same disk does not re-download).
        """
        resolved_dir = Path(model_dir) if model_dir else None

        if not (resolved_dir and self._has_artifacts(resolved_dir)):
            if not repo_id:
                raise ModelNotLoadedError(
                    f"ONNX BERT artifacts not found in {resolved_dir}, and no "
                    "BERT_ONNX_REPO_ID is configured. Run "
                    "backend/training/export_onnx.py, then push_onnx_to_hub.py."
                )
            from huggingface_hub import snapshot_download

            try:
                resolved_dir = Path(
                    snapshot_download(repo_id=repo_id, repo_type="model")
                )
            except Exception as exc:  # noqa: BLE001
                raise ModelNotLoadedError(
                    f"Failed to download ONNX BERT from Hugging Face Hub repo "
                    f"{repo_id}: {exc}"
                ) from exc

        self.model_dir = resolved_dir
        weights_path = self.model_dir / _WEIGHTS_FILENAME
        tokenizer_path = self.model_dir / _TOKENIZER_FILENAME

        if not weights_path.exists() or not tokenizer_path.exists():
            raise ModelNotLoadedError(
                f"ONNX BERT artifacts not found in {self.model_dir} "
                f"(expected {_WEIGHTS_FILENAME} and {_TOKENIZER_FILENAME}). "
                "Run backend/training/export_onnx.py, then push_onnx_to_hub.py."
            )

        config_path = self.model_dir / "export_config.json"
        self.max_length = _DEFAULT_MAX_LENGTH
        if config_path.exists():
            self.max_length = json.loads(config_path.read_text()).get(
                "max_length", _DEFAULT_MAX_LENGTH
            )

        try:
            # Single-threaded intra-op: Render's free tier is 1 shared vCPU,
            # so letting onnxruntime spawn its default (CPU-count-sized)
            # thread pool would mean threads contending for one core instead
            # of helping. CPUExecutionProvider is the only provider installed
            # (onnxruntime, not onnxruntime-gpu) and is explicit here so a
            # silent fallback is never a surprise.
            session_options = ort.SessionOptions()
            session_options.intra_op_num_threads = 1
            # The CPU arena allocator's default growth strategy rounds each
            # new allocation up to the next power of two and keeps the chunks
            # around for reuse -- a sensible trade for a high-QPS service with
            # RAM to spare, and the wrong one on Render's free 512MB ceiling,
            # where measured RSS landed at ~449MB (88% of the limit) with it
            # on. kSameAsRequested allocates exactly what's asked for instead
            # of pre-growing the pool, trading a little speed for headroom
            # that matters more here. See Caveat 63.
            session_options.add_session_config_entry(
                "session.use_env_allocators", "0"
            )
            session_options.add_session_config_entry(
                "memory.enable_memory_arena_shrinkage", "cpu:0"
            )
            self._session = ort.InferenceSession(
                str(weights_path),
                sess_options=session_options,
                providers=[
                    (
                        "CPUExecutionProvider",
                        {"arena_extend_strategy": "kSameAsRequested"},
                    )
                ],
            )
            self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
        except Exception as exc:  # noqa: BLE001
            raise ModelNotLoadedError(
                f"Failed to load the ONNX BERT model from {self.model_dir}: {exc}"
            ) from exc

        self._tokenizer.enable_truncation(max_length=self.max_length)
        self._tokenizer.enable_padding(pad_token="[PAD]", pad_id=self._pad_id())
        self.model_source = f"onnx:{self.model_dir}"

    @staticmethod
    def _has_artifacts(directory: Path) -> bool:
        return (directory / _WEIGHTS_FILENAME).exists() and (directory / _TOKENIZER_FILENAME).exists()

    def _pad_id(self) -> int:
        pad_id = self._tokenizer.token_to_id("[PAD]")
        return pad_id if pad_id is not None else 0

    def _encode(self, texts: list[str]):
        """Tokenize a batch and return the three ONNX input arrays.

        `tokenizers`' own batch padding (enabled in __init__) pads every row
        in the call to the longest row in THAT call -- the same "pad to the
        batch, not to max_length" policy train_bert.py uses, for the same
        reason: less wasted compute on padding tokens.
        """
        encodings = self._tokenizer.encode_batch(texts)
        input_ids = np.array([e.ids for e in encodings], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        token_type_ids = np.array([e.type_ids for e in encodings], dtype=np.int64)
        return input_ids, attention_mask, token_type_ids, encodings

    @staticmethod
    def _softmax(logits: np.ndarray) -> np.ndarray:
        shifted = logits - logits.max(axis=-1, keepdims=True)  # numerical stability
        exp = np.exp(shifted)
        return exp / exp.sum(axis=-1, keepdims=True)

    def predict(self, text: str) -> dict:
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")
        return self.predict_batch([text])[0]

    def predict_batch(self, texts: list[str]) -> list[dict]:
        if not texts:
            return []
        for text in texts:
            if text is None or not text.strip():
                raise InvalidInputError("Input texts must not be empty.")

        try:
            input_ids, attention_mask, token_type_ids, _ = self._encode(list(texts))
            (logits, _attn) = self._session.run(
                ["logits", "last_layer_attention"],
                {
                    "input_ids": input_ids,
                    "attention_mask": attention_mask,
                    "token_type_ids": token_type_ids,
                },
            )
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"BERT (ONNX) inference failed: {exc}") from exc

        probabilities = self._softmax(logits)
        label_ids = probabilities.argmax(axis=-1)
        confidences = probabilities.max(axis=-1)
        return [
            {
                "label": label_to_name(int(label_id)),
                "label_id": int(label_id),
                "confidence": round(float(confidence), 4),
            }
            for label_id, confidence in zip(label_ids.tolist(), confidences.tolist())
        ]

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        """Full class-probability matrix, ordered [P(Negative), P(Positive)] -- for LIME."""
        if not texts:
            return np.empty((0, 2))
        input_ids, attention_mask, token_type_ids, _ = self._encode(list(texts))
        (logits, _attn) = self._session.run(
            ["logits", "last_layer_attention"],
            {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            },
        )
        return self._softmax(logits)

    def explain_attention(self, text: str) -> dict:
        """Stretch goal S1, served from the ONNX graph's second output.

        Identical semantics to BERTClassifier.explain_attention (mean over
        heads, [CLS] row, [CLS]-to-itself zeroed before normalising) -- the
        ONNX graph was exported specifically to carry this tensor out (see
        export_onnx.py's _ExportWrapper) so this feature works unchanged on
        Render, not just locally.
        """
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")

        try:
            input_ids, attention_mask, token_type_ids, encodings = self._encode([text])
            logits, last_layer_attn = self._session.run(
                ["logits", "last_layer_attention"],
                {
                    "input_ids": input_ids,
                    "attention_mask": attention_mask,
                    "token_type_ids": token_type_ids,
                },
            )
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"BERT (ONNX) attention extraction failed: {exc}") from exc

        # last_layer_attn: (batch=1, heads, seq, seq). Average over heads,
        # take the [CLS] row (index 0) -- identical reduction to
        # BERTClassifier.explain_attention.
        cls_attention = last_layer_attn[0].mean(axis=0)[0]

        tokens = encodings[0].tokens
        display_weights = cls_attention.copy()
        if tokens and tokens[0] == "[CLS]":
            display_weights[0] = 0.0

        max_weight = float(display_weights.max()) if display_weights.size else 1.0
        normalised = (display_weights / max_weight) if max_weight > 0 else display_weights

        probabilities = self._softmax(logits)[0]
        label_id = int(probabilities.argmax())
        confidence = float(probabilities[label_id])

        return {
            "label": label_to_name(label_id),
            "label_id": label_id,
            "confidence": round(confidence, 4),
            "tokens": [
                {"token": token, "weight": round(float(weight), 4)}
                for token, weight in zip(tokens, normalised)
            ],
        }
