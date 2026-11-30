"""POST /api/v1/explain/attention and /explain/lime -- stretch goals S1 and S2.

See backend/explain.py's module docstring for why both exist rather than just
one. Both endpoints reuse registry.get() and its existing 503 behaviour, so a
request for an explanation while the relevant model is still training fails
exactly the same documented way a /predict request would.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, status

from backend.explain import explain_lime
from backend.model_registry import registry
from backend.models.errors import InferenceError, InvalidInputError, ModelNotLoadedError
from backend.schemas import (
    AttentionExplainRequest,
    AttentionExplainResponse,
    ErrorResponse,
    LimeExplainRequest,
    LimeExplainResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/explain", tags=["explainability"])

_ERROR_RESPONSES = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse, "description": "Empty or unusable input text"},
    status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": ErrorResponse, "description": "Explanation failed"},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse, "description": "Model not loaded yet"},
}


@router.post(
    "/attention",
    response_model=AttentionExplainResponse,
    summary="Stretch goal S1: highlight the words BERT's last layer attended to",
    responses=_ERROR_RESPONSES,
)
def explain_attention(request: AttentionExplainRequest):
    """Show which tokens BERT's final attention layer focused on for [CLS].

    BERT-only: TF-IDF has no attention mechanism to visualise, so this route
    does not take a `model` field -- there is nothing else it could mean.
    """
    try:
        classifier = registry.get("bert")
    except ModelNotLoadedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Model not loaded yet. {exc}",
        ) from exc

    try:
        result = classifier.explain_attention(request.text)
    except InvalidInputError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except InferenceError as exc:
        logger.exception("Attention extraction failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Explanation failed: {exc}",
        ) from exc

    return AttentionExplainResponse(text=request.text, **result)


@router.post(
    "/lime",
    response_model=LimeExplainResponse,
    summary="Stretch goal S2: LIME explanation, works for BERT or TF-IDF",
    responses=_ERROR_RESPONSES,
)
def explain_with_lime(request: LimeExplainRequest):
    """Explain a prediction by perturbing the input and measuring the effect.

    Unlike /explain/attention, this works for either model -- LIME only needs
    `predict_proba`, which both classifiers expose identically (see
    backend/explain.py). Noticeably slower than a normal prediction: it reruns
    inference ~200 times per call to fit the local explanation.
    """
    model_name = request.model.value
    try:
        classifier = registry.get(model_name)
    except ModelNotLoadedError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Model not loaded yet. {exc}",
        ) from exc

    try:
        result = explain_lime(classifier, request.text, num_features=request.num_features)
    except InvalidInputError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 -- LIME/sklearn/torch can all raise here
        logger.exception("LIME explanation failed for model=%s", model_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Explanation failed: {exc}",
        ) from exc

    return LimeExplainResponse(text=request.text, model_used=model_name, **result)
