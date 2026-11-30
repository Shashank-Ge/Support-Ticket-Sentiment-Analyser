"""POST /api/v1/batch -- classify up to 100 texts in one request."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException, status

from backend.config import MAX_BATCH_SIZE
from backend.model_registry import registry
from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError
from backend.prediction_log import log_prediction
from backend.schemas import (
    BatchRequest,
    BatchResponse,
    BatchResultItem,
    BatchSummary,
    ErrorResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["prediction"])


def _build_summary(labels: list[str]) -> BatchSummary:
    """Count labels and turn them into percentages.

    Percentages are rounded to one decimal to match the PRD's example (66.7 /
    33.3). Note they will not always sum to exactly 100.0 because of that
    rounding -- which is correct behaviour for displayed figures, and worth
    knowing before someone "fixes" it by fudging the second value.
    """
    total = len(labels)
    positive = sum(1 for label in labels if label == "Positive")
    negative = total - positive
    return BatchSummary(
        total=total,
        positive_count=positive,
        negative_count=negative,
        # Guarding against total == 0 is belt-and-braces: the schema enforces
        # min_length=1, so an empty list never reaches here.
        positive_percentage=round(100 * positive / total, 1) if total else 0.0,
        negative_percentage=round(100 * negative / total, 1) if total else 0.0,
    )


@router.post(
    "/batch",
    response_model=BatchResponse,
    summary=f"Classify a batch of up to {MAX_BATCH_SIZE} texts",
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse, "description": "Empty or invalid input text"},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"model": ErrorResponse, "description": f"More than {MAX_BATCH_SIZE} texts, or a malformed body"},
        status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": ErrorResponse, "description": "Model inference failure"},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse, "description": "Model not loaded yet"},
    },
)
def batch_predict(request: BatchRequest):
    """Classify many texts at once and return per-text results plus an aggregate summary.

    Capped at 100 texts per request (PRD section 7.3, `MAX_BATCH_SIZE`).
    Exceeding the cap is rejected by the request schema, which FastAPI reports as HTTP 422
    with the offending field named -- more useful to a client than a bare 400.

    `model` accepts `"bert"` or `"tfidf"`. `"both"` is rejected (422), because a
    single `summary` block cannot describe two models' disagreeing predictions
    without inventing a tie-break rule the PRD never specifies; call this
    endpoint once per model instead.

    Inference runs as ONE batched call into the model, not a loop of single
    predictions -- for BERT that is a single padded forward pass, which is
    several times faster than N separate ones.
    """
    model_name = request.model.value

    try:
        classifier = registry.get(model_name)
    except ModelNotLoadedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Model not loaded yet. {exc}",
        ) from exc

    started = time.perf_counter()
    try:
        predictions = classifier.predict_batch(request.texts)
    except InvalidInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except InferenceError as exc:
        logger.exception("Batch inference failed for model=%s", model_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model inference failure: {exc}",
        ) from exc
    total_ms = int((time.perf_counter() - started) * 1000)

    results = [
        BatchResultItem(
            text=text,
            label=prediction["label"],
            label_id=prediction["label_id"],
            confidence=prediction["confidence"],
        )
        for text, prediction in zip(request.texts, predictions)
    ]

    # Each prediction is logged individually so the Dashboard's trend chart
    # treats a batch of 50 as 50 data points, not one.
    for item in results:
        log_prediction(
            text=item.text,
            label=item.label,
            confidence=item.confidence,
            model=model_name,
        )

    return BatchResponse(
        results=results,
        summary=_build_summary([item.label for item in results]),
        model_used=model_name,
        total_processing_time_ms=total_ms,
    )
