"""Serving wrapper around the trained TF-IDF + Logistic Regression pipeline.

This is the inference-time counterpart to backend/training/train_tfidf.py.
The training script owns "how the model is built"; this file owns "how the
model is used", and the two share exactly one thing: the .pkl on disk and the
`normalize_text` preprocessor baked into it.
"""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np

from backend.data.data_loader import label_to_name
from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError

# Imported for its side effect on unpickling, not to be called here. The
# pickled vectorizer holds a reference to backend.preprocessing.normalize_text
# and pickle re-imports it by that path during joblib.load; importing it here
# makes that dependency explicit to a reader (and to linters) instead of
# looking like an unused module. See backend/preprocessing.py.
from backend.preprocessing import normalize_text  # noqa: F401

# Resolved from this file's location rather than the process working directory,
# so the model is found whether the app is launched from PROJECT/, from a
# Docker WORKDIR, or from pytest.
PIPELINE_PATH = Path(__file__).resolve().parent.parent / "saved_models" / "tfidf_pipeline.pkl"


class TFIDFClassifier:
    """Loads the pickled sklearn pipeline once and answers predictions from memory.

    Loading once (PRD section 7.3) is not a micro-optimisation: `joblib.load`
    on this 456 KB pickle costs tens of milliseconds, which would otherwise be
    paid on *every* request and would dominate the ~1 ms the actual prediction
    takes.

    Thread safety: no locking is needed, and that is a property of the design
    rather than an oversight. After `__init__` returns, `self._pipeline` is
    treated as strictly read-only -- nothing in this class ever calls `.fit()`
    or mutates the vectorizer's vocabulary. sklearn's `predict`/`predict_proba`
    are pure functions of (model, input): they allocate their own output arrays
    and touch no shared mutable state. So N concurrent request handlers calling
    `.predict()` on the same instance is safe. (This would NOT hold if we
    supported online learning -- then a lock would be mandatory.)
    """

    #: Reported by /health and /predict so the client knows which model answered.
    name = "tfidf"

    def __init__(self, pipeline_path: Path | str = PIPELINE_PATH) -> None:
        self.pipeline_path = Path(pipeline_path)

        if not self.pipeline_path.exists():
            raise ModelNotLoadedError(
                f"TF-IDF pipeline not found at {self.pipeline_path}. "
                "Train it first: python -m backend.training.train_tfidf"
            )

        try:
            self._pipeline = joblib.load(self.pipeline_path)
        except Exception as exc:  # noqa: BLE001 -- unpickling can fail many ways
            # A corrupt or version-mismatched pickle is a deployment problem, not
            # a request problem, so it surfaces as "not loaded" (-> HTTP 503) and
            # keeps the original cause attached for the server log.
            raise ModelNotLoadedError(
                f"Failed to load the TF-IDF pipeline at {self.pipeline_path}: {exc}"
            ) from exc

        # `classes_` is the label ordering the classifier actually learned. We
        # read it instead of assuming [0, 1], because predict_proba's columns
        # follow this array -- if it were ever [1, 0], assuming would silently
        # invert every confidence score in the application.
        self._classes = list(self._pipeline.named_steps["classifier"].classes_)

    def predict(self, text: str) -> dict:
        """Classify one string.

        Returns:
            {"label": "Positive"|"Negative", "label_id": 0|1, "confidence": float}

        Raises:
            InvalidInputError: text is empty or whitespace only.
            InferenceError: the pipeline raised while predicting.
        """
        if text is None or not text.strip():
            raise InvalidInputError("Input text must not be empty.")

        try:
            # predict_proba returns shape (1, n_classes) for a 1-element batch.
            probabilities = self._pipeline.predict_proba([text])[0]
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"TF-IDF inference failed: {exc}") from exc

        best_index = int(probabilities.argmax())
        label_id = int(self._classes[best_index])
        return {
            "label": label_to_name(label_id),
            "label_id": label_id,
            # Confidence = the winning class probability, i.e. how sure the model
            # is about the label it returned (not P(positive) -- that would read
            # as "low confidence" for a confidently-negative prediction).
            "confidence": round(float(probabilities[best_index]), 4),
        }

    def predict_batch(self, texts: list[str]) -> list[dict]:
        """Classify many strings in one vectorizer pass.

        Worth having as its own method: TfidfVectorizer.transform on a list of
        100 texts is substantially cheaper than 100 separate calls, because the
        sparse matrix is built once.
        """
        if not texts:
            return []
        for text in texts:
            if text is None or not text.strip():
                raise InvalidInputError("Input texts must not be empty.")

        try:
            probability_rows = self._pipeline.predict_proba(texts)
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"TF-IDF batch inference failed: {exc}") from exc

        results = []
        for probabilities in probability_rows:
            best_index = int(probabilities.argmax())
            label_id = int(self._classes[best_index])
            results.append(
                {
                    "label": label_to_name(label_id),
                    "label_id": label_id,
                    "confidence": round(float(probabilities[best_index]), 4),
                }
            )
        return results


    def predict_proba(self, texts: list[str]) -> np.ndarray:
        """Full class-probability matrix, ordered [P(Negative), P(Positive)].

        Stretch goal S2 (LIME): LIME perturbs a sentence into many variants
        (dropping words) and needs the *full* probability distribution for
        each one to fit a local linear explanation -- not just the winning
        label's confidence, which is all predict()/predict_batch() expose.

        Re-ordered to the fixed [Negative, Positive] axis (rather than
        whatever order self._classes happens to hold) so this lines up with
        BERTClassifier.predict_proba's columns -- `backend/explain.py` calls
        either model through the same interface without caring which one it
        got.
        """
        if not texts:
            return np.empty((0, 2))
        try:
            raw = self._pipeline.predict_proba(list(texts))
        except Exception as exc:  # noqa: BLE001
            raise InferenceError(f"TF-IDF inference failed: {exc}") from exc

        ordered = np.zeros((raw.shape[0], 2))
        for column_index, label_id in enumerate(self._classes):
            ordered[:, int(label_id)] = raw[:, column_index]
        return ordered


if __name__ == "__main__":
    # Smoke test: `python -m backend.models.tfidf_baseline` from PROJECT/.
    classifier = TFIDFClassifier()
    for sample in [
        "Absolutely brilliant service, thank you so much!",
        "My ticket has been ignored for three weeks. Unacceptable.",
    ]:
        print(f"{sample!r} -> {classifier.predict(sample)}")
    print("batch ->", classifier.predict_batch(["great", "awful"]))
