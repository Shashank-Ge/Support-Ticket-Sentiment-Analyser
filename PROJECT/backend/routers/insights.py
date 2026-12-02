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
from backend.insights import Theme, build_insights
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

    Always returns deterministic, offline theme data (backend/insights.py).
    If `GROQ_API_KEY` is configured, that data is additionally polished into
    better prose by an LLM (backend/llm_polish.py) -- `ai_polished` in the
    response says whether that happened. Either way the counts, percentages
    and example quotes are the same real data; polish only touches wording.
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

    return InsightsResponse(
        negative_themes=[_to_theme_out(t) for t in facts.negative_themes],
        critical_urgent=[_to_theme_out(t) for t in facts.critical_urgent],
        critical_not_urgent=[_to_theme_out(t) for t in facts.critical_not_urgent],
        urgent_minor=[_to_theme_out(t) for t in facts.urgent_minor],
        low_priority=[_to_theme_out(t) for t in facts.low_priority],
        appreciation_points=[_to_theme_out(t) for t in facts.appreciation_points],
        negative_total=facts.negative_total,
        positive_total=facts.positive_total,
        ai_polished=ai_polished,
    )
