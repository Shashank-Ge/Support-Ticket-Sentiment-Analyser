"""GET /api/v1/metrics -- the BERT-vs-baseline comparison the project exists to show."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, HTTPException, status

from backend.config import METRICS_REPORT_PATH
from backend.schemas import (
    ErrorResponse,
    ImprovementMetrics,
    MetricsResponse,
    ModelMetrics,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["metrics"])

# The keys the two training scripts write their reports under.
_BERT_KEY = "bert"
_TFIDF_KEY = "tfidf_baseline"

_REQUIRED_METRIC_FIELDS = ("accuracy", "f1_score", "precision", "recall")


def _read_report() -> dict:
    """Load metrics_report.json, tolerating absence and corruption.

    This endpoint is read by the frontend's /report page on every visit, so it
    must not 500 because a training script happens to be mid-write. Missing
    file -> empty dict (handled upstream as "nothing trained yet"); unparseable
    file -> 500, because that is a genuine server-side problem worth surfacing.
    """
    if not METRICS_REPORT_PATH.exists():
        return {}
    try:
        return json.loads(METRICS_REPORT_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        logger.error("metrics_report.json is not valid JSON: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "The metrics report on disk is corrupt. Re-run "
                "backend.training.train_tfidf to regenerate it."
            ),
        ) from exc


def _extract(report: dict, key: str) -> ModelMetrics | None:
    """Pull one model's four headline metrics out of its (much larger) report entry.

    The training scripts also store training_config, per-epoch history and
    timings. Those belong in the markdown evaluation report, not in an API
    response the frontend renders into four stat tiles, so this projects the
    entry down to just the contract in the PRD.

    Returns None if the entry is missing or incomplete -- a half-written entry
    is treated as "not ready", not as zeros, because reporting 0.0 accuracy
    would be an actively misleading number to put on a dashboard.
    """
    entry = report.get(key)
    if not isinstance(entry, dict):
        return None
    if any(field not in entry for field in _REQUIRED_METRIC_FIELDS):
        logger.warning("metrics_report.json['%s'] is incomplete; treating as pending", key)
        return None
    return ModelMetrics(
        accuracy=entry["accuracy"],
        f1_score=entry["f1_score"],
        precision=entry["precision"],
        recall=entry["recall"],
        evaluation_set=entry.get("evaluation_set", "GLUE SST-2 dev split (872 examples)"),
    )


def _format_delta(better: float, baseline: float) -> str:
    """Format a difference as a signed percentage-point string, e.g. "+8.03%".

    Percentage POINTS, not a relative change: 0.93 vs 0.85 is reported as
    "+8.00%", meaning eight points of accuracy, which is how model comparisons
    are conventionally quoted. The sign is always explicit so a regression
    reads unmistakably as "-1.20%" rather than being mistaken for a gain.
    """
    return f"{(better - baseline) * 100:+.2f}%"


def _improvement(
    bert: ModelMetrics | None, tfidf: ModelMetrics | None
) -> ImprovementMetrics | None:
    """BERT's gain over the baseline, or None if either side is missing.

    Returning None rather than a zeroed block is the honest option while BERT
    is still training: "we have not measured this yet" and "the models are
    equal" are very different claims.
    """
    if bert is None or tfidf is None:
        return None
    return ImprovementMetrics(
        accuracy_delta=_format_delta(bert.accuracy, tfidf.accuracy),
        f1_delta=_format_delta(bert.f1_score, tfidf.f1_score),
    )


@router.get(
    "/metrics",
    response_model=MetricsResponse,
    summary="Compare the fine-tuned BERT model against the TF-IDF baseline",
    responses={
        status.HTTP_500_INTERNAL_SERVER_ERROR: {
            "model": ErrorResponse,
            "description": "The metrics report on disk is unreadable",
        }
    },
)
def get_metrics():
    """Return both models' evaluation metrics and BERT's improvement over the baseline.

    All figures are measured on the 872-row GLUE SST-2 **validation** split.
    The `test` split is not used anywhere in this project because GLUE withholds
    its labels (every one is -1), making local scoring impossible -- see
    `Challenges and Caveats/52-test-split-is-unlabelled.md`.

    Any of the three blocks may be `null`:

    - `tfidf_baseline` is null if the baseline has not been trained.
    - `bert` is null while fine-tuning is still running (~1 hour on CPU), so
      this endpoint stays usable throughout the project's build.
    - `improvement` is null unless BOTH models have been measured, since a
      delta against a missing number is meaningless.
    """
    report = _read_report()
    bert = _extract(report, _BERT_KEY)
    tfidf = _extract(report, _TFIDF_KEY)
    return MetricsResponse(bert=bert, tfidf_baseline=tfidf, improvement=_improvement(bert, tfidf))
