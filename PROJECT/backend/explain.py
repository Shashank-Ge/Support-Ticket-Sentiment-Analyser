"""Model explainability -- PRD stretch goal S1 (attention) and S2 (LIME).

Two different, complementary ways to answer "why did the model say that":

- Attention (backend/models/bert_classifier.py's explain_attention): what did
  the model's internal attention mechanism focus on. Fast (one forward pass),
  BERT-only (TF-IDF has no attention), and a heuristic -- attention weight is
  correlated with importance but is not proof of it.

- LIME, here: perturb the real input (systematically dropping words), observe
  how the prediction actually MOVES, and fit a small interpretable model to
  that relationship. Slower (dozens of extra forward/inference passes per
  explanation) but model-agnostic (works for BERT AND TF-IDF through the same
  code path) and measures something a fixed internal weight cannot: causal
  sensitivity of the output to each word actually being there.

Shipping both, rather than picking one, is deliberate: a presentation that can
show "here is what the attention mechanism focused on" AND "here is what
happens to the prediction if I remove this word, measured directly" covers the
two mainstream flavours of NLP explainability the PRD names (section 15, S1).
"""

from __future__ import annotations

import numpy as np
from lime.lime_text import LimeTextExplainer

from backend.data.data_loader import LABEL_NAMES
from backend.models.errors import InvalidInputError

# Fixed class order matching label_to_name: index 0 = Negative, 1 = Positive.
# Both TFIDFClassifier.predict_proba and BERTClassifier.predict_proba return
# columns in exactly this order (see their docstrings), which is what makes
# this function model-agnostic -- it never needs to know which model it got.
_explainer = LimeTextExplainer(class_names=LABEL_NAMES)


def explain_lime(classifier, text: str, num_features: int = 6) -> dict:
    """Explain one prediction by perturbing the text and fitting a local model.

    Args:
        classifier: anything exposing `.predict_proba(list[str]) -> (N, 2)
            ndarray` -- i.e. a TFIDFClassifier or BERTClassifier instance.
            Passed in rather than looked up here so this function has zero
            knowledge of the model registry and is trivially testable with a
            fake classifier.
        text: the sentence to explain.
        num_features: how many top contributing words to return.

    Returns:
        {"label": ..., "label_id": ..., "confidence": ...,
         "top_features": [{"word": str, "weight": float}, ...]}
        weight > 0 pushed the prediction TOWARD the predicted label; weight < 0
        pushed AWAY from it (i.e. toward the other class). Sorted by
        |weight| descending, so the most decisive words come first regardless
        of direction.

    Raises:
        InvalidInputError: text is empty, or too short for LIME to perturb
            meaningfully (it needs at least one word it can remove).
    """
    if text is None or not text.strip():
        raise InvalidInputError("Input text must not be empty.")
    if len(text.strip().split()) < 2:
        raise InvalidInputError(
            "LIME needs at least two words to perturb -- it explains a "
            "prediction by seeing what changes when individual words are "
            "removed, which is not meaningful for a single-word input."
        )

    def predict_proba_fn(perturbed_texts: list[str]) -> np.ndarray:
        # LIME's contract: give it a function from list[str] to (N, n_classes)
        # probabilities. It calls this dozens of times per explanation (once
        # per randomly-perturbed variant of the input), which is why LIME is
        # noticeably slower than a direct prediction or an attention lookup --
        # this is effectively re-running the model several dozen times.
        return classifier.predict_proba(perturbed_texts)

    # Needed BEFORE explain_instance, not after: LimeTextExplainer defaults to
    # computing a local explanation for label (1,) ONLY ("Positive") -- a
    # Negative prediction has no entry in explanation.local_exp at all, and
    # as_list(label=0) raises KeyError. Passing `labels=(predicted_label_id,)`
    # explicitly tells LIME which class we actually need explained, which is
    # whichever one the model predicted, not whichever one LIME assumes by
    # default. See Challenges and Caveats/08.
    probabilities = predict_proba_fn([text])[0]
    predicted_label_id = int(probabilities.argmax())

    explanation = _explainer.explain_instance(
        text,
        predict_proba_fn,
        labels=(predicted_label_id,),
        num_features=num_features,
        num_samples=200,  # fewer than LIME's default 5000: keeps this at
        # roughly a second even on BERT/CPU, which matters because the PRD's
        # own latency target (predict < 500ms) does not apply here but the
        # person waiting for a demo response still does.
    )

    # explanation.as_list(label=...) returns [(word, weight), ...] where weight
    # is that word's contribution to THAT label's probability. Asking for the
    # predicted label's own list, not label 1 unconditionally, is what makes
    # "positive weight = pushed toward the predicted label" true regardless of
    # which label won.
    word_weights = explanation.as_list(label=predicted_label_id)
    word_weights.sort(key=lambda pair: abs(pair[1]), reverse=True)

    return {
        "label": LABEL_NAMES[predicted_label_id],
        "label_id": predicted_label_id,
        "confidence": round(float(probabilities[predicted_label_id]), 4),
        "top_features": [
            {"word": word, "weight": round(float(weight), 4)}
            for word, weight in word_weights[:num_features]
        ],
    }
