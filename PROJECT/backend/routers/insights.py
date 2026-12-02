"""POST /api/v1/insights -- summarize an already-classified batch into
root-cause themes and prioritized action items.

Deliberately separate from /batch: this endpoint does no model inference at
all, so a slow/failed LLM-polish call (backend/llm_polish.py) can never
block or fail the classification the caller already has. It takes the
`results` array /batch (or an extension scan) already produced and only
summarizes it.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from backend import llm_polish
from backend.insights import (
    QUADRANT_CRITICAL_NOT_URGENT,
    QUADRANT_CRITICAL_URGENT,
    QUADRANT_LOW_PRIORITY,
    QUADRANT_URGENT_MINOR,
    Theme,
    bucket_by_quadrant,
    build_insights,
)
from backend.schemas import InsightsRequest, InsightsResponse, ThemeOut

logger = logging.getLogger(__name__)
router = APIRouter(tags=["insights"])


def _to_theme_out(theme: Theme) -> ThemeOut:
    return ThemeOut(
        id=theme.id,
        label=theme.label,
        count=theme.count,
        pct_of_label=theme.pct_of_label,
        pct_of_total=theme.pct_of_total,
        avg_confidence=theme.avg_confidence,
        examples=theme.examples,
        critical=theme.critical,
        urgent=theme.urgent,
        quadrant=theme.quadrant,
        summary=theme.summary,
        action=theme.action,
    )


@router.post(
    "/insights",
    response_model=InsightsResponse,
    summary="Summarize a classified batch into root causes, priority actions, and appreciation points",
)
def get_insights(request: InsightsRequest):
    """Cluster `request.results` into themes and split them into priorities.

    Always returns deterministic, offline theme data (backend/insights.py),
    whose critical/urgent judgment comes from a keyword list tuned for SaaS
    support tickets. If `GROQ_API_KEY` is configured, an LLM re-labels and
    re-prioritizes every theme after reading its real example quotes --
    adapting to whatever is actually being reviewed (movie, product,
    service, ticket, anything) rather than assuming "support ticket" --
    and `ai_polished` says whether that happened. Quadrant bucketing runs
    AFTER that override, so a theme the LLM reclassifies lands in its
    corrected section rather than the rule-based guess's one.
    """
    items = [
        {"text": r.text, "label": r.label, "confidence": r.confidence} for r in request.results
    ]
    facts = build_insights(items)

    ai_polished = False
    try:
        polished = llm_polish.polish(facts)
    except Exception:  # noqa: BLE001 -- polish failures must never break this endpoint
        logger.exception("Unexpected error calling llm_polish.polish; using offline theme text.")
        polished = None

    if polished:
        llm_polish.apply_polish(facts, polished)
        ai_polished = True

    sections = bucket_by_quadrant(facts.negative_themes)

    return InsightsResponse(
        negative_themes=[_to_theme_out(t) for t in facts.negative_themes],
        critical_urgent=[_to_theme_out(t) for t in sections[QUADRANT_CRITICAL_URGENT]],
        critical_not_urgent=[_to_theme_out(t) for t in sections[QUADRANT_CRITICAL_NOT_URGENT]],
        urgent_minor=[_to_theme_out(t) for t in sections[QUADRANT_URGENT_MINOR]],
        low_priority=[_to_theme_out(t) for t in sections[QUADRANT_LOW_PRIORITY]],
        appreciation_points=[_to_theme_out(t) for t in facts.appreciation_points],
        negative_total=facts.negative_total,
        positive_total=facts.positive_total,
        ai_polished=ai_polished,
    )
