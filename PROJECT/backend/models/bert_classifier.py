"""Serving wrapper around the fine-tuned BERT sentiment classifier.

Loads the artifacts written by backend/training/train_bert.py's
`save_pretrained(...)` call into `backend/saved_models/bert/`.

The single most important behaviour in this file is what happens when those
artifacts are NOT there. BERT fine-tuning takes roughly two hours on CPU (no
usable GPU -- see Challenges and Caveats/02), so "the API is starting while the
model does not exist yet" is the normal case during development, not an edge
case. Construction raises ModelNotLoadedError, main.py catches it, and the app
serves TF-IDF and /health regardless, with /predict?model=bert returning the
PRD's documented 503.
"""

from __future__ import annotations

from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from backend.data.data_loader import label_to_name
from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError

MODEL_DIR = Path(__file__).resolve().parent.parent / "saved_models" / "bert"

# Must match train_bert.py's MAX_LENGTH. A mismatch would not raise -- it would
# just truncate differently at inference than during training, degrading
# accuracy silently. Duplicated as a constant (rather than imported) because
# importing the training module would pull in the whole training stack.
MAX_LENGTH = 64

# The files `save_pretrained` always writes. `training_log.json` is written by
# our script from step 1, so its presence proves nothing -- checking for the
# config and the weights is what actually tells us training *finished*.
_CONFIG_FILENAME = "config.json"
_WEIGHT_FILENAMES = ("model.safetensors", "pytorch_model.bin")


class BERTClassifier:
    """Loads the fine-tuned transformer once at startup and serves predictions.

    Thread safety: as with TFIDFClassifier, no lock is required. The model is
    put in `eval()` mode once in `__init__` and never mutated afterwards, and
    every forward pass runs under `torch.no_grad()`, so no autograd graph or
    gradient buffer is shared between calls. PyTorch module parameters are
    read-only during inference, and each call allocates its own activation
    tensors, which makes concurrent `forward` calls on one module safe. The two
    things that would break this -- calling `.train()`, or mutating module
    buffers -- this class never does.
    """

    name = "bert"

    def __init__(self, model_dir: Path | str = MODEL_DIR) -> None:
        self.model_dir = Path(model_dir)
        # CPU-only by design: the installed torch is a CPU build and the training
        # run was CPU too. `.cuda()` would raise here, so we do not pretend.
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        self._assert_artifacts_present()

        try:
            self._tokenizer = AutoTokenizer.from_pretrained(str(self.model_dir))
            self._model = AutoModelForSequenceClassification.from_pretrained(
                str(self.model_dir)
            )
        except Exception as exc:  # noqa: BLE001 -- transformers raises many types
            raise ModelNotLoadedError(
                f"Failed to load the fine-tuned BERT model at {self.model_dir}: {exc}"
            ) from exc

        self._model.to(self.device)
        # eval() disables dropout and switches batch-norm-style layers to
        # inference behaviour. Forgetting it is a classic bug: the model still
        # "works", but dropout stays active and predictions become
        # non-deterministic between identical requests.
        self._model.eval()

    def _assert_artifacts_present(self) -> None:
        """Fail fast and legibly when training has not finished yet."""
        if not self.model_dir.is_dir():
            raise ModelNotLoadedError(
                f"BERT model directory {self.model_dir} does not exist. "
                "Train it first: python -m backend.training.train_bert"
            )
        if not (self.model_dir / _CONFIG_FILENAME).exists():
            raise ModelNotLoadedError(
                f"No {_CONFIG_FILENAME} in {self.model_dir}: BERT fine-tuning has "
                "not finished writing its artifacts yet."
            )
        if not any((self.model_dir / name).exists() for name in _WEIGHT_FILENAMES):
            raise ModelNotLoadedError(
                f"No model weights ({' or '.join(_WEIGHT_FILENAMES)}) in "
                f"{self.model_dir}: BERT fine-tuning has not finished yet."
            )

    @torch.no_grad()
    def predict(self, text: str) -> dict:
        """Classify one string.

        Returns:
            {"label": "Positive"|"Negative", "label_id": 0|1, "confidence": float}

        Raises:
            InvalidInputError: text is empty or whitespace only.
            InferenceError: the forward pass failed.
        """
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")
        return self.predict_batch([text])[0]

    @torch.no_grad()
    def predict_batch(self, texts: list[str]) -> list[dict]:
        """Classify many strings in a single padded forward pass.

        Batching is a real win for a transformer: one forward pass over a
        padded (N, seq_len) tensor is far cheaper than N passes, because the
        matrix multiplications saturate the CPU's vector units instead of
        being dominated by per-call Python and dispatch overhead.

        The `@torch.no_grad()` decorator is what keeps inference cheap -- it
        stops PyTorch building an autograd graph, which would otherwise retain
        every intermediate activation for a backward pass that never comes.
        """
        if not texts:
            return []
        for text in texts:
            if text is None or not text.strip():
                raise InvalidInputError("Input texts must not be empty.")

        try:
            encoded = self._tokenizer(
                texts,
                truncation=True,
                max_length=MAX_LENGTH,
                padding=True,       # pad to the longest row in THIS batch
                return_tensors="pt",
            )
            encoded = {key: value.to(self.device) for key, value in encoded.items()}
            logits = self._model(**encoded).logits
            # Logits are unbounded real numbers; softmax turns them into a
            # probability distribution so "confidence" is comparable to the
            # TF-IDF model's predict_proba output. Comparing raw logits between
            # the two models would be meaningless.
            probabilities = torch.softmax(logits, dim=-1)
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"BERT inference failed: {exc}") from exc

        confidences, label_ids = probabilities.max(dim=-1)
        return [
            {
                "label": label_to_name(int(label_id)),
                "label_id": int(label_id),
                "confidence": round(float(confidence), 4),
            }
            for label_id, confidence in zip(label_ids.tolist(), confidences.tolist())
        ]


if __name__ == "__main__":
    # Smoke test: `python -m backend.models.bert_classifier` from PROJECT/.
    # Prints the 503-path message cleanly if training is still running.
    try:
        classifier = BERTClassifier()
    except ModelNotLoadedError as error:
        print(f"BERT not available yet (this is the HTTP 503 path): {error}")
    else:
        for sample in [
            "Absolutely brilliant service, thank you so much!",
            "My ticket has been ignored for three weeks. Unacceptable.",
        ]:
            print(f"{sample!r} -> {classifier.predict(sample)}")
