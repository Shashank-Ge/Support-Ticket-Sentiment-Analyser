"""GET /api/v1/health -- liveness plus which models are actually loaded."""

from __future__ import annotations

from fastapi import APIRouter

from backend.config import API_VERSION
from backend.model_registry import registry
from backend.schemas import HealthResponse

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service health and model load status",
)
def health():
    """Report that the API is up, and which classifiers are ready to serve.

    `status` is always `"healthy"` when this responds at all -- if the process
    were unhealthy there would be no response to read. The useful information
    is the two booleans: they are how the frontend decides whether to offer
    BERT in its model picker, and how you tell "BERT is still training" apart
    from "BERT is broken" without reading server logs.

    This endpoint deliberately never returns a non-200. A health check that
    fails because an optional component is missing cannot be used as a
    liveness probe, and BERT is optional by design here (the app is expected
    to run during the hour its weights are still being written).
    """
    return HealthResponse(
        status="healthy",
        bert_model_loaded=registry.bert is not None,
        tfidf_model_loaded=registry.tfidf is not None,
        version=API_VERSION,
    )
