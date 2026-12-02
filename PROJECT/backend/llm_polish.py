"""Optional AI understanding pass for the Insights report (backend/insights.py).

This is deliberately the ONLY part of the Insights feature that touches the
network or costs anything, and it is the ONLY part that actually
understands what is being reviewed. backend.insights's rule-based pass
(TF-IDF clustering + a curated support-ticket keyword list for
critical/urgent) is domain-blind by construction: it was tuned for SaaS
support tickets, so a batch of movie reviews comes back with labels like
"Believe" or "Lazy" (whatever word scored highest in TF-IDF) and a priority
grid that is nearly always "low priority" (none of "refund"/"outage"/"can't
log in" mean anything for a film). That is an acceptable free, offline
baseline -- not a good final answer for an arbitrary domain.

When GROQ_API_KEY is configured, this module hands the LLM the real
example quotes from every cluster and asks it to REDO the labeling and
prioritization with actual understanding: infer what kind of thing is
being reviewed (software, a film, a restaurant, a physical product,
whatever the examples show) and calibrate the theme label, the
critical/urgent judgment, and the suggested fix to fit that -- not to force
a "support team should investigate" framing onto a movie that already
shipped. The rule-based pass still does the (free, scalable) clustering;
only the per-cluster label/summary/critical/urgent/action can be
overridden here, and only grounded in the counts/percentages/quotes it was
actually given -- never a new fact invented from nothing.

Works against any OpenAI-compatible chat-completions endpoint (Groq by
default; Gemini's and OpenRouter's OpenAI-compat endpoints both work too by
pointing GROQ_BASE_URL/GROQ_MODEL at them -- see backend/config.py).
"""

from __future__ import annotations

import json
import logging

import httpx

from backend.config import GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL
from backend.insights import InsightsFacts, Theme, classify_quadrant

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 20.0

# How many real example quotes (spread across different clusters) to show
# the model up front, so it can infer the domain before it starts judging
# individual clusters -- without this, nothing tells it "this is movie
# reviews, not support tickets" before it has to decide what "critical"
# means for cluster #1.
MAX_CONTEXT_QUOTES = 20

SYSTEM_PROMPT = (
    "You are triaging a batch of customer feedback (reviews, tickets, or "
    "comments -- you don't know which yet) into a priority grid. You will "
    "first see a handful of real example quotes sampled across the whole "
    "batch under \"context_quotes\" -- read them and work out what is "
    "actually being reviewed (a software product, a movie, a restaurant, a "
    "physical product, a service, anything) and what \"critical\" and "
    "\"urgent\" should even mean for that kind of thing. A software outage "
    "is urgent because people are blocked right now; a plot hole in a "
    "released film is not \"urgent\" in that sense even if it's a serious "
    "(critical) flaw -- calibrate to the actual domain, don't force a "
    "generic \"support ticket\" frame onto content that isn't one.\n\n"
    "Then you will see a JSON list of \"themes\" -- clusters already formed "
    "by an offline algorithm, each with an id, a rough auto-generated "
    "label (often just the most statistically distinctive word, not "
    "necessarily a good name), a ticket count, percentage shares, a "
    "rule-based critical/urgent guess (tuned for software support tickets "
    "specifically -- treat it as a weak hint, not an answer), and 2-3 real "
    "example quotes. For EACH theme, using ONLY the quotes and numbers you "
    "were given (never invent a fact, number, or quote that isn't there), "
    "decide:\n"
    "- `label`: a short (2-5 word), specific, human-readable name for what "
    "this cluster is actually about -- replace the crude auto-generated "
    "one.\n"
    "- `summary`: one crisp sentence on the root cause (kind=\"negative\") "
    "or what's being praised (kind=\"positive\"), in plain English suited "
    "to the domain you inferred.\n"
    "- for kind=\"negative\" themes only: `critical` (true/false, serious "
    "impact regardless of volume) and `urgent` (true/false, needs "
    "attention soon in whatever sense fits this domain -- not always "
    "\"right now\"), plus `action`: ONE concrete, domain-appropriate next "
    "step (a code fix for a software bug, a note for a filmmaker/chef/"
    "manufacturer on future work, a direct customer response, whatever "
    "actually fits -- never generic \"investigate and resolve\" filler).\n\n"
    'Respond with ONLY a JSON object of the exact shape {"items": '
    '[{"id": <int>, "label": "<string>", "summary": "<string>", '
    '"critical": <bool or null>, "urgent": <bool or null>, '
    '"action": "<string or null>"}]}, one entry per input theme, no '
    "surrounding prose. For kind=\"positive\" themes, set critical, urgent "
    "and action to null."
)


def _context_quotes(facts: InsightsFacts) -> list[str]:
    """One real quote per theme (negative themes first), capped at
    MAX_CONTEXT_QUOTES -- enough spread across different clusters for the
    model to infer the domain without ballooning the request.
    """
    quotes = []
    for theme in (*facts.negative_themes, *facts.appreciation_points):
        if theme.examples:
            quotes.append(theme.examples[0])
    return quotes[:MAX_CONTEXT_QUOTES]


def _theme_payload(theme: Theme, kind: str) -> dict:
    return {
        "id": theme.id,
        "kind": kind,
        "current_label": theme.label,
        "count": theme.count,
        "pct_of_label": round(theme.pct_of_label * 100, 1),
        "pct_of_total": round(theme.pct_of_total * 100, 1),
        "rule_based_critical_guess": theme.critical if kind == "negative" else None,
        "rule_based_urgent_guess": theme.urgent if kind == "negative" else None,
        "example_quotes": theme.examples[:3],
    }


def _is_configured() -> bool:
    return bool(GROQ_API_KEY)


def polish(facts: InsightsFacts) -> dict[int, dict] | None:
    """Ask the configured LLM to re-label and re-prioritize `facts`'s themes.

    Returns a mapping of theme id -> {"label", "summary", "critical",
    "urgent", "action"} (any of which may be absent/None), or None if no
    key is configured, the request failed, or the response could not be
    parsed -- in every one of those cases the caller keeps the
    deterministic, rule-based fallback from backend.insights unchanged.
    """
    if not _is_configured():
        return None

    themes = [
        *((t, "negative") for t in facts.negative_themes),
        *((t, "positive") for t in facts.appreciation_points),
    ]
    if not themes:
        return None

    payload = {
        "context_quotes": _context_quotes(facts),
        "themes": [_theme_payload(theme, kind) for theme, kind in themes],
    }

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
                # Groq's gpt-oss models are reasoning models: with no cap,
                # a batch of a few dozen themes can spend the ENTIRE
                # completion budget on internal reasoning and return empty
                # content, which fails Groq's own JSON-mode validation with
                # a 400 -- verified empirically against a real 19-theme
                # batch. Low reasoning effort + a generous explicit token
                # cap leaves room for the actual JSON answer.
                "reasoning_effort": "low",
                "max_completion_tokens": 8000,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(payload)},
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
            "label": item.get("label"),
            "summary": item.get("summary"),
            "critical": item.get("critical"),
            "urgent": item.get("urgent"),
            "action": item.get("action"),
        }
    return result or None


def apply_polish(facts: InsightsFacts, polished: dict[int, dict]) -> None:
    """Merge polished data onto `facts`'s themes in place, id-matched.

    A theme missing from `polished` (the LLM skipped/mangled it) simply
    keeps its deterministic fallback text -- never left blank. Only
    negative themes (identified by `theme.action is not None`, which the
    rule-based pass only ever sets on the negative side) can have their
    critical/urgent/action overridden; positive themes only get a label/
    summary rewrite. Re-deriving `quadrant` here (not just critical/urgent)
    is what lets backend.insights.bucket_by_quadrant, called after this,
    actually move a theme into its corrected section.
    """
    all_themes = [*facts.negative_themes, *facts.appreciation_points]
    for theme in all_themes:
        patch = polished.get(theme.id)
        if not patch:
            continue
        if patch.get("label"):
            theme.label = patch["label"]
        if patch.get("summary"):
            theme.summary = patch["summary"]

        if theme.action is None:
            continue  # positive/appreciation theme: nothing else to override

        if isinstance(patch.get("critical"), bool):
            theme.critical = patch["critical"]
        if isinstance(patch.get("urgent"), bool):
            theme.urgent = patch["urgent"]
        theme.quadrant = classify_quadrant(theme.critical, theme.urgent)
        if patch.get("action"):
            theme.action = patch["action"]
        elif patch.get("label") or patch.get("summary"):
            # The LLM relabelled/resummarized this theme but explicitly
            # returned no action -- it judged there's nothing to act on
            # (e.g. the underlying text doesn't actually read as a
            # complaint despite being on the negative side, a baseline-
            # classifier quirk seen in practice on out-of-domain text).
            # Leaving the old keyword-template fallback text in place
            # would clash with the new, better-understood label/summary,
            # so say plainly that nothing stood out instead.
            theme.action = "No clear action identified from the available context."
