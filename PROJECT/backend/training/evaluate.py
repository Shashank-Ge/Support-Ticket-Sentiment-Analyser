"""Generate the human-readable model comparison report.

Reads `backend/saved_models/metrics_report.json` -- written by train_tfidf.py
and train_bert.py -- and renders `PROJECT/docs/evaluation_report.md`.

This script computes nothing itself, by design. Metrics are produced exactly
once, by the script that trained the model, on the split that model was
evaluated against. If this file recomputed them it would be a second,
independent implementation of the same arithmetic, free to disagree with the
API's /metrics endpoint -- and the version shown in the report would be the one
nobody had tested. Here it only formats.

Safe to run at any point: while BERT fine-tuning is still going, it emits the
baseline's numbers with the BERT column marked pending, and can simply be
re-run afterwards.

Run from the PROJECT directory:
    .venv/Scripts/python.exe -m backend.training.evaluate
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
METRICS_PATH = _BACKEND_DIR / "saved_models" / "metrics_report.json"
REPORT_PATH = _BACKEND_DIR.parent / "docs" / "evaluation_report.md"

# The four headline metrics, in the order the report's rows appear.
_METRIC_ROWS = [
    ("accuracy", "Accuracy"),
    ("f1_score", "F1 score"),
    ("precision", "Precision"),
    ("recall", "Recall"),
]

# PRD section 12.1 success criteria, used to mark each metric met / not met.
_PRD_TARGETS = {
    "bert": {"accuracy": 0.91, "f1_score": 0.91, "precision": 0.90, "recall": 0.90},
    "tfidf_baseline": {"accuracy": 0.83, "f1_score": 0.83, "precision": 0.82, "recall": 0.82},
}

_PENDING = "_pending_"


def load_report() -> dict:
    """Read metrics_report.json, or return {} if neither model has run yet."""
    if not METRICS_PATH.exists():
        return {}
    try:
        return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f"{METRICS_PATH} is not valid JSON ({exc}). Re-run the training "
            "scripts to regenerate it."
        ) from exc


def _percent(entry: dict | None, field: str) -> str:
    """Format one metric as a percentage, or as a pending marker if unavailable."""
    if not entry or field not in entry:
        return _PENDING
    return f"{entry[field] * 100:.2f}%"


def _delta(bert: dict | None, tfidf: dict | None, field: str) -> str:
    """BERT minus baseline in percentage POINTS, explicitly signed.

    Matches the formatting of the /metrics endpoint's `improvement` block so
    the report and the API can never quote different-looking numbers for the
    same comparison.
    """
    if not bert or not tfidf or field not in bert or field not in tfidf:
        return _PENDING
    return f"{(bert[field] - tfidf[field]) * 100:+.2f}%"


def _target_note(entry: dict | None, model_key: str, field: str) -> str:
    """Whether this metric met its PRD target -- stated plainly either way.

    Reporting a miss as a miss is the point. A report that silently omits the
    metrics that fell short is not an evaluation, it is marketing.
    """
    target = _PRD_TARGETS[model_key][field]
    if not entry or field not in entry:
        return f"target >= {target * 100:.0f}% (pending)"
    met = "met" if entry[field] >= target else "**not met**"
    return f"target >= {target * 100:.0f}% ({met})"


def build_markdown(report: dict) -> str:
    """Render the full report. Works with either, both, or neither model present."""
    bert = report.get("bert")
    tfidf = report.get("tfidf_baseline")

    lines: list[str] = []
    add = lines.append

    add("# Evaluation Report: Fine-tuned BERT vs. TF-IDF Baseline")
    add("")
    add("**Project:** Support-Ticket Sentiment Classifier  ")
    add(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')} by "
        "`backend/training/evaluate.py`  ")
    add("**Evaluation set:** GLUE SST-2 validation split, 872 examples  ")
    add("**Task:** binary sentiment classification (Negative = 0, Positive = 1)")
    add("")
    add("> This file is generated. Do not edit it by hand -- change the training "
        "scripts and re-run `python -m backend.training.evaluate`.")
    add("")

    # --- Status banner -----------------------------------------------------
    if bert is None and tfidf is None:
        add("## No results yet")
        add("")
        add("Neither model has been trained. Run:")
        add("")
        add("```")
        add("python -m backend.training.train_tfidf   # ~30 seconds")
        add("python -m backend.training.train_bert    # ~1 hour on CPU")
        add("```")
        return "\n".join(lines) + "\n"

    if bert is None:
        add("> **BERT results pending.** Fine-tuning had not finished when this "
            "report was generated, so the BERT column below is incomplete. "
            "Re-run `python -m backend.training.evaluate` once "
            "`backend/training/train_bert.py` has written its metrics.")
        add("")

    # --- Headline comparison ----------------------------------------------
    add("## Results")
    add("")
    add("| Metric | TF-IDF + LogReg (baseline) | Fine-tuned BERT | Improvement |")
    add("|---|---|---|---|")
    for field, label in _METRIC_ROWS:
        add(
            f"| {label} | {_percent(tfidf, field)} | {_percent(bert, field)} "
            f"| {_delta(bert, tfidf, field)} |"
        )
    add("")
    add("Improvement is in **percentage points** (BERT minus baseline), not "
        "relative change.")
    add("")

    # --- Against the PRD's targets ----------------------------------------
    add("## Against the PRD's success criteria")
    add("")
    add("| Metric | Baseline (measured / target) | BERT (measured / target) |")
    add("|---|---|---|")
    for field, label in _METRIC_ROWS:
        add(
            f"| {label} | {_percent(tfidf, field)} — "
            f"{_target_note(tfidf, 'tfidf_baseline', field)} "
            f"| {_percent(bert, field)} — {_target_note(bert, 'bert', field)} |"
        )
    add("")

    # --- Training configuration -------------------------------------------
    add("## Methodology")
    add("")
    add("### Evaluation set")
    add("")
    add("Every figure above is measured on the **872-row GLUE SST-2 validation "
        "split** (the \"dev\" split), which neither model saw during training.")
    add("")
    add("GLUE's `test` split is deliberately not used: its labels are all "
        "withheld (every value is `-1`), so it cannot be scored locally. See "
        "`Challenges and Caveats/52-test-split-is-unlabelled.md`.")
    add("")

    if tfidf:
        config = tfidf.get("training_config", {})
        add("### Baseline: TF-IDF + Logistic Regression")
        add("")
        add(f"- Trained on **all {config.get('train_examples', 67349):,} rows** of "
            "the SST-2 train split (fitting a sparse linear model is cheap -- "
            f"{tfidf.get('training_seconds', '?')}s).")
        add(f"- `TfidfVectorizer(max_features={config.get('max_features')}, "
            f"ngram_range={tuple(config.get('ngram_range', (1, 2)))})` — unigrams "
            "and bigrams, so negations like \"not good\" survive as a single feature.")
        add("- Preprocessing: lowercase, strip punctuation and special characters. "
            "No stemming and no stopword removal -- stopwords (\"not\", \"no\", "
            "\"but\") carry real sentiment signal.")
        add(f"- `LogisticRegression(C={config.get('C')}, "
            f"solver='{config.get('solver')}', max_iter={config.get('max_iter')})`.")
        add(f"- Learned vocabulary: {config.get('vocabulary_size', '?'):,} terms.")
        add("")

    if bert:
        config = bert.get("training_config", {})
        add("### Fine-tuned BERT")
        add("")
        add(f"- Base model: `{bert.get('base_model', 'bert-base-uncased')}` "
            "(110M parameters).")
        add(f"- `AdamW`, learning rate {config.get('learning_rate')}, weight decay "
            f"{config.get('weight_decay')}, {config.get('warmup_ratio', 0.1):.0%} "
            "linear warmup.")
        add(f"- Batch size {config.get('batch_size')}, max sequence length "
            f"{config.get('max_length')}, {config.get('epochs')} epoch(s).")
        add(f"- Trained on **{config.get('train_examples', '?'):,}** examples on "
            f"**{config.get('device', 'cpu')}**.")
        if bert.get("total_training_minutes"):
            add(f"- Total training time: {bert['total_training_minutes']} minutes.")
        add("")

        history = bert.get("history_by_epoch") or []
        if len(history) > 1:
            add("Per-epoch validation metrics:")
            add("")
            add("| Epoch | Loss | Accuracy | F1 | Minutes |")
            add("|---|---|---|---|---|")
            for row in history:
                add(
                    f"| {row.get('epoch')} | {row.get('loss', '-')} "
                    f"| {row.get('accuracy', 0) * 100:.2f}% "
                    f"| {row.get('f1_score', 0) * 100:.2f}% "
                    f"| {row.get('minutes', '-')} |"
                )
            add("")

        if bert.get("note"):
            add(f"> {bert['note']}")
            add("")

    # --- Honest caveats ---------------------------------------------------
    add("## Honest caveats")
    add("")
    add("These are limitations of the delivered system, not excuses. The full "
        "log lives in the repository's `Challenges and Caveats/` folder.")
    add("")
    add("1. **No usable local GPU, so BERT was first fine-tuned on CPU — "
        "which forced a same-night scope cut, and later an abandoned 7.5-hour "
        "retrain.** The original same-night build subsampled the training set "
        "to 20,000 rows for 1 epoch rather than the PRD's full 67,349 rows / "
        "3 epochs, to fit a CPU-only deadline (91.63% accuracy / 91.81% F1 — "
        "still in git history). With the deadline lifted, the full-spec retrain "
        "was re-attempted unattended on CPU, measured at ~12 hours; it was "
        "deliberately abandoned ~7.5 hours in (step 1895/2105 of epoch 2/3, "
        "~90%) in favor of a **free Google Colab T4 GPU**, which completed the "
        "identical 67,349-row/3-epoch spec in **27.5 minutes total** — the "
        "numbers above. The honest lesson: a free GPU was available the whole "
        "time and should have been the first thing tried, not the CPU. See "
        "`Challenges and Caveats/02-no-usable-gpu-cpu-training.md`, "
        "`53-training-data-subsampled-for-cpu-time-budget.md`, and "
        "`59-full-spec-retrain-on-cpu.md`.")
    add("")
    add("2. **Domain mismatch: trained on movie reviews, deployed for support "
        "tickets.** SST-2 is Rotten Tomatoes review sentences. The product is a "
        "support-ticket classifier. Sentiment transfers reasonably, but "
        "support-specific vocabulary (refunds, SLAs, outages) is out of "
        "distribution, and the reported accuracy is accuracy *on movie reviews* "
        "— it is an upper bound on real support-ticket performance, not a "
        "measurement of it. See "
        "`Challenges and Caveats/51-domain-mismatch-movie-reviews.md`.")
    add("")
    add("3. **The baseline was not tuned on the evaluation set.** Its "
        "hyperparameters are the PRD's specified values. A hyperparameter search "
        "was run against a held-out slice of the *training* data and is "
        "documented in "
        "`Challenges and Caveats/54-baseline-under-target-honest-reporting.md` "
        "— notably, configurations that scored better on held-out training data "
        "scored *worse* on the dev split, because SST-2's train split is short "
        "phrase fragments while its dev split is complete sentences. Tuning "
        "directly on the dev split would have inflated these figures while "
        "making them meaningless.")
    add("")

    add("## Reproducing this report")
    add("")
    add("```")
    add("python -m backend.training.train_tfidf   # writes tfidf_pipeline.pkl + metrics")
    add("python -m backend.training.train_bert    # writes saved_models/bert/ + metrics")
    add("python -m backend.training.evaluate      # regenerates this file")
    add("```")
    add("")
    add("The same figures are served live by the API at `GET /api/v1/metrics`, "
        "read from the same `metrics_report.json`.")

    return "\n".join(lines) + "\n"


def print_console_summary(report: dict) -> None:
    """Print a compact table, so running the script is informative on its own."""
    bert = report.get("bert")
    tfidf = report.get("tfidf_baseline")

    print("=" * 68)
    print("MODEL COMPARISON -- GLUE SST-2 dev split (872 examples)")
    print("=" * 68)
    print(f"{'Metric':<12} {'TF-IDF':>12} {'BERT':>12} {'Delta':>12}")
    print("-" * 68)
    for field, label in _METRIC_ROWS:
        print(
            f"{label:<12} {_percent(tfidf, field):>12} "
            f"{_percent(bert, field):>12} {_delta(bert, tfidf, field):>12}"
        )
    print("-" * 68)
    if bert is None:
        print("NOTE: BERT results pending -- fine-tuning has not finished.")


def main() -> None:
    report = load_report()
    print_console_summary(report)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(build_markdown(report), encoding="utf-8")
    print(f"\nWrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
