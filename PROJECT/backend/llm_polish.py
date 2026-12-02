"""Optional AI polish for the Insights report (backend/insights.py).

This is deliberately the ONLY part of the Insights feature that touches the
network or costs anything. `backend.insights.build_insights` already
produces a complete, correct fact-sheet -- real counts, real percentages,
real example quotes -- for free, offline, every time. This module's one job
is to ask an LLM to turn those facts into better-written prose without
changing what they say, so a bad/slow/rate-limited/unconfigured call can
never make the feature wrong, only less polished.

Works against any OpenAI-compatible chat-completions endpoint (Groq by
default; Gemini's and OpenRouter's OpenAI-compat endpoints both work too by
pointing GROQ_BASE_URL/GROQ_MODEL at them -- see backend/config.py). Chosen
over the provider's native SDK so swapping providers is a config change, not
a code change, and so this stays a single small HTTP call via `httpx`
(already a dependency) rather than a new package.
"""

from __future__ import annotations

import json
import logging

import httpx

from backend.config import GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL
from backend.insights import InsightsFacts, Theme

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 15.0

SYSTEM_PROMPT = (
    "You are a support-operations analyst triaging customer feedback into a "
    "priority grid. You will be given a JSON list of issue themes already "
    "extracted from real customer tickets/reviews -- each with an id, a "
    "short keyword label, a ticket count, percentage shares, whether it was "
    "flagged critical (high business impact) and/or urgent (can't wait), "
    "and a couple of real example quotes. Read the quotes and understand "
    "what is actually going wrong (or right, for kind=\"positive\" themes) "
    "before writing. Your ONLY job is to rewrite each theme's `summary` "
    "(one crisp sentence describing the root cause, or for positive themes "
    "what customers like, in plain English) and, for kind=\"negative\" "
    "themes, an `action` sentence: a concrete, specific POSSIBLE FIX the "
    "support/engineering team could take, inferred from what the quotes "
    "actually describe -- not a generic \"investigate this\" filler. "
    "Do NOT invent new themes, numbers, or facts that are not present in "
    "the input -- only rephrase what is given, grounded in the provided "
    "counts, percentages and quotes. Respond with ONLY a JSON object of the "
    'exact shape {"items": [{"id": <int>, "summary": "<string>", '
    '"action": "<string or null>"}]}, one entry per input theme, no '
    "surrounding prose."
)


def _theme_payload(theme: Theme, kind: str) -> dict:
    return {
        "id": theme.id,
        "kind": kind,
        "label": theme.label,
        "count": theme.count,
        "pct_of_label": round(theme.pct_of_label * 100, 1),
        "pct_of_total": round(theme.pct_of_total * 100, 1),
        "critical": theme.critical,
        "urgent": theme.urgent,
        "example_quotes": theme.examples[:2],
    }


def _is_configured() -> bool:
    return bool(GROQ_API_KEY)


def polish(facts: InsightsFacts) -> dict[int, dict] | None:
    """Ask the configured LLM to polish `facts`'s theme text.

    Returns a mapping of theme id -> {"summary": str, "action": str | None},
    or None if no key is configured, the request failed, or the response
    could not be parsed -- in every one of those cases the caller keeps the
    deterministic fallback text from backend.insights unchanged.
    """
    if not _is_configured():
        return None

    themes = [
        *((t, "negative") for t in facts.negative_themes),
        *((t, "positive") for t in facts.appreciation_points),
    ]
    if not themes:
        return None

    payload = [_theme_payload(theme, kind) for theme, kind in themes]

    try:
        response = httpx.post(
            f"{GROQ_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps({"themes": payload})},
                ],
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        items = parsed["items"]
    except Exception:  # noqa: BLE001 -- network/HTTP/JSON/shape failures all degrade the same way
        logger.warning("LLM polish call failed; falling back to offline theme text.", exc_info=True)
        return None

    result: dict[int, dict] = {}
    for item in items:
        try:
            theme_id = int(item["id"])
        except (KeyError, TypeError, ValueError):
            continue
        result[theme_id] = {
            "summary": item.get("summary"),
            "action": item.get("action"),
        }
    return result or None


def apply_polish(facts: InsightsFacts, polished: dict[int, dict]) -> None:
    """Merge polished text onto `facts`'s themes in place, id-matched.

    A theme missing from `polished` (the LLM skipped/mangled it) simply
    keeps its deterministic fallback text -- never left blank.
    """
    all_themes = [*facts.negative_themes, *facts.appreciation_points]
    for theme in all_themes:
        patch = polished.get(theme.id)
        if not patch:
            continue
        if patch.get("summary"):
            theme.summary = patch["summary"]
        if theme.action is not None and patch.get("action"):
            theme.action = patch["action"]
