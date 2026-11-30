"""POST /api/v1/predict -- classify a single piece of text."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException, status

from backend.model_registry import registry
from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError
from backend.prediction_log import log_prediction
from backend.schemas import (
    ComparisonResponse,
    ErrorResponse,
    ModelChoice,
    ModelPrediction,
    PredictRequest,
    PredictResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["prediction"])

# Documented failure responses, shared by both endpoints so /docs shows clients
# every status code they must handle (PRD section 8.3).
_ERROR_RESPONSES = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse, "description": "Empty or invalid input text"},
    status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": ErrorResponse, "description": "Model inference failure"},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse, "description": "Model not loaded yet"},
}


def _run_single(model_name: str, text: str) -> tuple[dict, int]:
    """Predict with one model, returning (prediction, elapsed_ms).

    Translates the model layer's exceptions into the PRD's HTTP status codes.
    Doing it here -- once -- is why neither endpoint body contains error
    plumbing, and why the 503 path behaves identically no matter how it is hit.
    """
    try:
        classifier = registry.get(model_name)
    except ModelNotLoadedError as exc:
        # The BERT-still-training case. 503 (not 500) because the request is
        # valid and will succeed later; the client should retry, not change it.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Model not loaded yet. {exc}",
        ) from exc

    # perf_counter, not time(): it is monotonic and high resolution, so a system
    # clock adjustment mid-request cannot produce a negative duration.
    started = time.perf_counter()
    try:
        prediction = classifier.predict(text)
    except InvalidInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except InferenceError as exc:
        # Logged with the traceback server-side; the client gets the message
        # without internals.
        logger.exception("Inference failed for model=%s", model_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model inference failure: {exc}",
        ) from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    log_prediction(
        text=text,
        label=prediction["label"],
        confidence=prediction["confidence"],
        model=model_name,
    )
    return prediction, elapsed_ms


@router.post(
    "/predict",
    response_model=PredictResponse | ComparisonResponse,
    summary="Classify one text as Positive or Negative",
    responses=_ERROR_RESPONSES,
)
def predict(request: PredictRequest):
    """Classify a single text with the fine-tuned BERT model, the TF-IDF baseline, or both.

    **Response shape depends on `model`:**

    - `"bert"` or `"tfidf"` -> a flat `PredictResponse`:
      `{text, label, label_id, confidence, model_used, processing_time_ms}`

    - `"both"` -> a `ComparisonResponse`, which the PRD does not specify an
      example for, so it is designed for the frontend's side-by-side view:
      ```json
      {
        "text": "...",
        "predictions": {
          "bert":  {"label": "Negative", "label_id": 0, "confidence": 0.98, "processing_time_ms": 142},
          "tfidf": {"label": "Negative", "label_id": 0, "confidence": 0.76, "processing_time_ms": 2}
        },
        "agreement": true,
        "unavailable": [],
        "model_used": "both",
        "processing_time_ms": 144
      }
      ```
      `agreement` is precomputed so the UI cannot get the comparison wrong, and
      `unavailable` lists any model that could not answer (e.g. BERT while it
      is still training) -- so "both" degrades to whichever model is ready
      instead of failing outright. It only returns 503 when *no* model is
      available.
    """
    if request.model is not ModelChoice.BOTH:
        model_name = request.model.value
        prediction, elapsed_ms = _run_single(model_name, request.text)
        return PredictResponse(
            text=request.text,
            label=prediction["label"],
            label_id=prediction["label_id"],
            confidence=prediction["confidence"],
            model_used=model_name,
            processing_time_ms=elapsed_ms,
        )

    # --- model == "both" ---------------------------------------------------
    total_started = time.perf_counter()
    predictions: dict[str, ModelPrediction] = {}
    unavailable: list[str] = []

    for model_name in ("bert", "tfidf"):
        try:
            # Reuses _run_single so a comparison request gets exactly the same
            # validation, logging and error semantics as a single request.
            prediction, elapsed_ms = _run_single(model_name, request.text)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
                unavailable.append(model_name)
                continue
            # 400 (bad text) and 500 (real failure) apply to the whole request,
            # so they propagate rather than being silently downgraded.
            raise
        predictions[model_name] = ModelPrediction(
            label=prediction["label"],
            label_id=prediction["label_id"],
            confidence=prediction["confidence"],
            processing_time_ms=elapsed_ms,
        )

    if not predictions:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Model not loaded yet: no classifier is currently available. "
                "Train them with backend.training.train_tfidf / train_bert."
            ),
        )

    distinct_labels = {p.label for p in predictions.values()}
    return ComparisonResponse(
        text=request.text,
        predictions=predictions,
        # None rather than True when only one model answered: "they agree" is
        # not a meaningful claim about a single prediction.
        agreement=(len(distinct_labels) == 1) if len(predictions) > 1 else None,
        unavailable=unavailable,
        processing_time_ms=int((time.perf_counter() - total_started) * 1000),
    )
