"""Train the TF-IDF + Logistic Regression baseline on SST-2.

Implements the baseline configuration from the PRD (sections 6.3 and 7.2):
  - Preprocessing: lowercase, strip punctuation and special characters
  - Vectorizer: TfidfVectorizer(max_features=10000, ngram_range=(1, 2))
  - Classifier: LogisticRegression

Why a baseline exists at all: the headline claim of this project is "fine-tuned
BERT beats classical NLP". That claim is worthless without a number to beat.
A baseline also acts as a sanity check on the data pipeline -- if TF-IDF scores
50% (coin-flip) on a balanced binary task, the labels are misaligned, and that
is far easier to spot here than inside a two-hour BERT run.

Unlike BERT (which had to be subsampled to fit a CPU time budget -- see
Challenges and Caveats/53), this trains on all 67,349 rows in about a minute,
because fitting a sparse linear model is cheap.

Run with:
    .venv/Scripts/python.exe -m backend.training.train_tfidf
from the PROJECT directory. Running it directly as a file will fail on the
`backend.` package imports, which is deliberate -- one import style everywhere.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline

from backend.data.data_loader import (
    LABEL_NAMES,
    get_train_texts_and_labels,
    get_validation_texts_and_labels,
    label_to_name,
)

# Imported, never redefined here. The pickled vectorizer records this function
# by its module path, so it MUST resolve to backend.preprocessing rather than
# to this script's "__main__" -- see backend/preprocessing.py's docstring.
from backend.preprocessing import normalize_text

# ---------------------------------------------------------------------------
# Configuration -- every tunable in one place, matching PRD section 7.2
# ---------------------------------------------------------------------------
MAX_FEATURES = 10_000        # vocabulary cap; keeps the .pkl small and fast
NGRAM_RANGE = (1, 2)         # unigrams + bigrams, so "not good" survives
MAX_ITER = 1_000             # lbfgs needs well over the default 100 to converge here
C_REGULARIZATION = 1.0       # sklearn default; left explicit so it is a choice, not an accident
RANDOM_STATE = 42            # same seed as the BERT run, so both are reproducible

_SAVED_MODELS_DIR = Path(__file__).resolve().parent.parent / "saved_models"
PIPELINE_PATH = _SAVED_MODELS_DIR / "tfidf_pipeline.pkl"
METRICS_PATH = _SAVED_MODELS_DIR / "metrics_report.json"

EVALUATION_SET_LABEL = "GLUE SST-2 dev split (872 examples)"


def build_pipeline() -> Pipeline:
    """Assemble the vectorizer + classifier as a single sklearn Pipeline.

    Using a Pipeline rather than two separate objects matters for deployment:
    joblib.dump writes ONE file, and the API cannot possibly load a vectorizer
    that disagrees with its classifier, because they are serialized together.
    """
    return Pipeline(
        steps=[
            (
                "tfidf",
                TfidfVectorizer(
                    max_features=MAX_FEATURES,
                    ngram_range=NGRAM_RANGE,
                    # Preprocessing is handed to the vectorizer rather than applied
                    # beforehand so that it travels inside the pickled pipeline --
                    # a caller who only has the .pkl still gets correct behaviour.
                    preprocessor=normalize_text,
                    sublinear_tf=True,   # log-scale term frequency: dampens repeated words
                    min_df=2,            # drop terms seen in a single document (mostly typos)
                ),
            ),
            (
                "classifier",
                LogisticRegression(
                    max_iter=MAX_ITER,
                    C=C_REGULARIZATION,
                    random_state=RANDOM_STATE,
                    # liblinear/lbfgs both work; lbfgs is the default and handles
                    # the 10k-dimensional sparse input well.
                    solver="lbfgs",
                ),
            ),
        ]
    )


def compute_metrics(true_labels: list[int], predicted_labels: list[int]) -> dict:
    """Accuracy, precision, recall and F1 for the positive class.

    `pos_label=1` is explicit: "Positive" is class 1 per the dataset's own
    ClassLabel ordering (see data_loader.LABEL_NAMES). Precision and recall are
    asymmetric metrics, so computing them against the wrong class silently
    reports a different model than the one you trained.
    """
    return {
        "accuracy": round(accuracy_score(true_labels, predicted_labels), 4),
        "f1_score": round(f1_score(true_labels, predicted_labels, pos_label=1), 4),
        "precision": round(precision_score(true_labels, predicted_labels, pos_label=1), 4),
        "recall": round(recall_score(true_labels, predicted_labels, pos_label=1), 4),
    }


def merge_into_metrics_report(key: str, payload: dict) -> None:
    """Write `payload` under `payload_key` in metrics_report.json, preserving siblings.

    Both training scripts write to this one file -- BERT under "bert", this one
    under "tfidf_baseline" -- and they finish at wildly different times (BERT
    takes two hours on CPU). A plain overwrite would mean whichever script
    finished second silently deleted the other's results. Read-modify-write
    keeps both. This is not atomic, but the two scripts are minutes apart at
    worst and never run concurrently in practice.
    """
    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    if METRICS_PATH.exists():
        try:
            report = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # A half-written file should not destroy a completed training run.
            # Start fresh rather than crashing after the expensive part is done.
            print(f"WARNING: {METRICS_PATH.name} was unreadable; rewriting it.")
            report = {}
    report[key] = payload
    METRICS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")


def train() -> dict:
    """Fit the baseline on the full train split, score it on the dev split, save both.

    Returns the metrics dict so callers (and the self-test below) can assert on it.
    """
    start = time.time()

    print("Loading SST-2 ...")
    train_texts, train_labels = get_train_texts_and_labels()
    val_texts, val_labels = get_validation_texts_and_labels()
    print(f"  train: {len(train_texts):,} rows")
    print(f"  dev:   {len(val_texts):,} rows")
    print(f"  example: {train_texts[0]!r}")
    print(f"  normalized: {normalize_text(train_texts[0])!r}")

    print(
        f"\nFitting TfidfVectorizer(max_features={MAX_FEATURES}, "
        f"ngram_range={NGRAM_RANGE}) + LogisticRegression ..."
    )
    pipeline = build_pipeline()
    pipeline.fit(train_texts, train_labels)

    vocabulary_size = len(pipeline.named_steps["tfidf"].vocabulary_)
    fit_seconds = time.time() - start
    print(f"  done in {fit_seconds:.1f}s; vocabulary = {vocabulary_size:,} terms")

    print("\nEvaluating on the dev split (never seen during fitting) ...")
    predictions = pipeline.predict(val_texts)
    metrics = compute_metrics(val_labels, list(predictions))

    for name, value in metrics.items():
        print(f"  {name:<10} {value:.4f}  ({value * 100:.2f}%)")

    print("\nPer-class detail:")
    print(
        classification_report(
            val_labels, predictions, target_names=LABEL_NAMES, digits=4
        )
    )
    # Rows = true label, columns = predicted label. Reading this is how you tell
    # "80% accuracy" from "80% accuracy but it never predicts Negative".
    print("Confusion matrix (rows = actual, cols = predicted):")
    matrix = confusion_matrix(val_labels, predictions)
    print(f"              {LABEL_NAMES[0]:>10} {LABEL_NAMES[1]:>10}")
    for index, row in enumerate(matrix):
        print(f"  actual {LABEL_NAMES[index]:<8} {row[0]:>8} {row[1]:>10}")

    _SAVED_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, PIPELINE_PATH)
    size_kb = PIPELINE_PATH.stat().st_size / 1024
    print(f"\nSaved pipeline -> {PIPELINE_PATH} ({size_kb:.0f} KB)")

    report = {
        "model": "tfidf_baseline",
        **metrics,
        "evaluation_set": EVALUATION_SET_LABEL,
        "training_config": {
            "vectorizer": "TfidfVectorizer",
            "max_features": MAX_FEATURES,
            "ngram_range": list(NGRAM_RANGE),
            "min_df": 2,
            "sublinear_tf": True,
            "classifier": "LogisticRegression",
            "solver": "lbfgs",
            "C": C_REGULARIZATION,
            "max_iter": MAX_ITER,
            "train_examples": len(train_texts),
            "vocabulary_size": vocabulary_size,
            "preprocessing": "lowercase + strip punctuation/special characters",
        },
        "training_seconds": round(fit_seconds, 1),
        "label_names": LABEL_NAMES,
    }
    merge_into_metrics_report("tfidf_baseline", report)
    print(f"Merged metrics -> {METRICS_PATH} (key: 'tfidf_baseline')")

    return metrics


def self_test() -> None:
    """Load the saved .pkl back from disk and predict on a few hand-written lines.

    This is the round-trip check that matters: training in memory proves nothing
    about whether the artifact the API will load actually works. Deliberately
    reloads from disk rather than reusing the in-memory pipeline.
    """
    print("\n" + "=" * 70)
    print("SELF-TEST: reloading the saved pipeline from disk")
    print("=" * 70)
    reloaded: Pipeline = joblib.load(PIPELINE_PATH)

    samples = [
        "This product is absolutely fantastic, I love it!",
        "Terrible experience. The support team never replied and I want a refund.",
        "The movie was a bit long but the acting was wonderful.",
    ]
    for sample in samples:
        # predict_proba returns one row per input, one column per class, in
        # pipeline.classes_ order. max() of the row is the model's confidence.
        probabilities = reloaded.predict_proba([sample])[0]
        label_id = int(probabilities.argmax())
        print(f"\n  text:       {sample}")
        print(f"  prediction: {label_to_name(label_id)} (label_id={label_id})")
        print(f"  confidence: {probabilities[label_id]:.4f}")
    print("\nRound-trip OK: the saved artifact loads and predicts.")


if __name__ == "__main__":
    train()
    self_test()
