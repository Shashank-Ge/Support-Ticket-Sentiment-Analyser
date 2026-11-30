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

import numpy as np
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from backend.config import BERT_HF_REPO_ID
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

        # Source resolution order: a local trained copy (fast, no network --
        # the normal case during development and the case this machine uses
        # right now) first; a Hugging Face Hub repo id second, ONLY if the
        # local directory has nothing usable. This is what lets the exact
        # same code run unmodified on a host like Render, where the ~418MB
        # weights cannot be committed to the git repo it builds from (GitHub's
        # 100MB per-file limit) -- see backend/training/push_to_hub.py and
        # Challenges and Caveats/56.
        if self._has_local_artifacts():
            source = str(self.model_dir)
            self.model_source = f"local:{self.model_dir}"
        elif BERT_HF_REPO_ID:
            source = BERT_HF_REPO_ID
            self.model_source = f"huggingface_hub:{BERT_HF_REPO_ID}"
        else:
            self._raise_not_found()
            return  # unreachable; satisfies static analysis

        try:
            self._tokenizer = AutoTokenizer.from_pretrained(source)
            # attn_implementation="eager" is required for explain_attention()
            # below: transformers 5.x defaults to the SDPA attention kernel,
            # which fuses the whole attention computation and never
            # materialises per-head probability tensors -- output_attentions=
            # True on the default implementation silently returns an EMPTY
            # tuple instead of raising, which is what made this bug non-obvious.
            # "eager" is mathematically identical (same computation, just not
            # kernel-fused), so predictions/confidence are unaffected -- this
            # is purely about being able to read the attention weights out.
            # See Challenges and Caveats/08.
            self._model = AutoModelForSequenceClassification.from_pretrained(
                source, attn_implementation="eager"
            )
        except Exception as exc:  # noqa: BLE001 -- transformers raises many types
            raise ModelNotLoadedError(
                f"Failed to load the fine-tuned BERT model from {source}: {exc}"
            ) from exc

        self._model.to(self.device)
        # eval() disables dropout and switches batch-norm-style layers to
        # inference behaviour. Forgetting it is a classic bug: the model still
        # "works", but dropout stays active and predictions become
        # non-deterministic between identical requests.
        self._model.eval()

    def _has_local_artifacts(self) -> bool:
        """Whether a complete, loadable model already sits on local disk."""
        return (
            self.model_dir.is_dir()
            and (self.model_dir / _CONFIG_FILENAME).exists()
            and any((self.model_dir / name).exists() for name in _WEIGHT_FILENAMES)
        )

    def _raise_not_found(self) -> None:
        """Fail fast and legibly when there is no local AND no Hub source.

        Three distinct causes get three distinct messages, because "the
        weights don't exist" and "I don't know where to look for them" are
        different problems with different fixes.
        """
        if not self.model_dir.is_dir():
            raise ModelNotLoadedError(
                f"BERT model directory {self.model_dir} does not exist, and no "
                "BERT_HF_REPO_ID is configured. Train it locally first: "
                "python -m backend.training.train_bert -- or set BERT_HF_REPO_ID "
                "to a Hugging Face Hub repo (see backend/training/push_to_hub.py)."
            )
        if not (self.model_dir / _CONFIG_FILENAME).exists():
            raise ModelNotLoadedError(
                f"No {_CONFIG_FILENAME} in {self.model_dir}, and no BERT_HF_REPO_ID "
                "is configured: BERT fine-tuning has not finished writing its "
                "artifacts yet, and there is no Hub fallback to use instead."
            )
        raise ModelNotLoadedError(
            f"No model weights ({' or '.join(_WEIGHT_FILENAMES)}) in "
            f"{self.model_dir}, and no BERT_HF_REPO_ID is configured: BERT "
            "fine-tuning has not finished yet, and there is no Hub fallback."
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

    @torch.no_grad()
    def predict_proba(self, texts: list[str]) -> np.ndarray:
        """Full class-probability matrix, ordered [P(Negative), P(Positive)].

        Stretch goal S2 (LIME): the same reason TFIDFClassifier has this
        method -- LIME needs both class probabilities for many perturbed
        copies of the input, not just the winning label's confidence.
        label_to_name's ordering (0=Negative, 1=Positive) IS this column
        order already, so no re-indexing is needed the way TF-IDF's
        `self._classes` required.
        """
        if not texts:
            return np.empty((0, 2))
        encoded = self._tokenizer(
            list(texts), truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt"
        )
        encoded = {key: value.to(self.device) for key, value in encoded.items()}
        logits = self._model(**encoded).logits
        return torch.softmax(logits, dim=-1).cpu().numpy()

    @torch.no_grad()
    def explain_attention(self, text: str) -> dict:
        """Stretch goal S1: which words BERT's last layer attended to for [CLS].

        BERT's final hidden state at the [CLS] position is what the
        classification head actually reads (see 03_bert_finetuning.ipynb for
        why) -- it is trained to accumulate a sentence summary there. The
        last attention layer's [CLS]-row therefore says, in a rough but
        genuine sense, "how much weight did the token that makes the decision
        place on each input token." Averaged across all 12 heads, since
        different heads specialise in different things and no single head is
        "the" sentiment signal.

        This is a real limitation, not a formality: attention weight is not
        proven to equal causal importance (a token can be attended to for
        reasons unrelated to sentiment, e.g. grammatical agreement). It is
        presented here as a heuristic indicator, which is the mainstream,
        honest framing of attention-based explanation in the literature --
        and it is why this project ALSO ships LIME (explain_lime in
        backend/explain.py), which measures something stronger: how the
        PREDICTION actually changes when a word is removed.

        Returns:
            {"label": ..., "label_id": ..., "confidence": ...,
             "tokens": [{"token": str, "weight": float}, ...]}
            weight is normalised to [0, 1] (max token = 1.0) so the frontend
            can map it directly to a highlight opacity.
        """
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")

        try:
            encoded = self._tokenizer(
                text, truncation=True, max_length=MAX_LENGTH, return_tensors="pt"
            )
            encoded = {key: value.to(self.device) for key, value in encoded.items()}
            output = self._model(**encoded, output_attentions=True)
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"BERT attention extraction failed: {exc}") from exc

        # output.attentions: tuple of 12 layers, each (batch=1, heads=12, seq, seq).
        # [-1] = last layer (closest to the decision), [0] = the one sequence in
        # this batch, mean(dim=0) = average over heads -> (seq, seq). Row 0 is
        # the [CLS] token's attention distribution over every token, itself
        # included.
        last_layer_attn = output.attentions[-1][0].mean(dim=0)
        cls_attention = last_layer_attn[0].cpu().numpy()

        token_ids = encoded["input_ids"][0].cpu().tolist()
        tokens = self._tokenizer.convert_ids_to_tokens(token_ids)

        # [CLS]'s attention to itself is structurally large (it is always a
        # valid, cheap attention target) and would otherwise dominate and
        # flatten every other token's bar in the UI to near-invisible.
        # Excluding it is a deliberate presentation choice, not a correctness
        # one -- the raw, unfiltered weights are still what drove the
        # prediction; this only affects which numbers get shown.
        display_weights = cls_attention.copy()
        if tokens and tokens[0] == self._tokenizer.cls_token:
            display_weights[0] = 0.0

        max_weight = float(display_weights.max()) if display_weights.size else 1.0
        normalised = (display_weights / max_weight) if max_weight > 0 else display_weights

        probabilities = torch.softmax(output.logits, dim=-1)[0]
        confidence, label_id = probabilities.max(dim=-1)

        return {
            "label": label_to_name(int(label_id)),
            "label_id": int(label_id),
            "confidence": round(float(confidence), 4),
            "tokens": [
                {"token": token, "weight": round(float(weight), 4)}
                for token, weight in zip(tokens, normalised)
            ],
        }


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
