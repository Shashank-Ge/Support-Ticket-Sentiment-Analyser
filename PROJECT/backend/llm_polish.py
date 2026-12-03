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

When GROQ_API_KEY is configured, this module hands the LLM EVERY review in
a cluster (not just a couple of samples -- capped only for pathological
cluster sizes, see MAX_REVIEWS_PER_CALL) and asks it to REDO the labeling
and prioritization with actual understanding: infer what kind of thing is
being reviewed (software, a film, a restaurant, a physical product,
whatever the reviews show) and calibrate the theme label, the
critical/urgent judgment, and the suggested fix to fit that -- not to force
a "support team should investigate" framing onto a movie that already
shipped. The rule-based pass still does the (free, scalable) clustering;
only the per-cluster label/summary/critical/urgent/action can be
overridden here, and only grounded in the reviews it was actually given --
never a new fact invented from nothing.

One LLM call PER theme, run concurrently (see _POOL below), rather than
one call describing every theme at once: a single combined request would
either have to cap each theme down to 2-3 quotes to keep the whole thing
small (exactly the "didn't really read the reviews" shallowness this
module exists to avoid), or blow past a reasoning model's token budget on
a large batch -- verified empirically: a 19-theme combined request made
Groq's gpt-oss-20b spend its entire completion budget on internal
reasoning and return empty content, failing Groq's JSON-mode validation
outright. Per-theme calls stay small regardless of how many OTHER themes
exist, and a single theme's call failing (rate limit, timeout) only costs
that one theme its polish, never the whole batch's.

Works against any OpenAI-compatible chat-completions endpoint (Groq by
default; Gemini's and OpenRouter's OpenAI-compat endpoints both work too by
pointing GROQ_BASE_URL/GROQ_MODEL at them -- see backend/config.py).
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx

from backend.config import GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL
from backend.insights import InsightsFacts, Theme, classify_quadrant

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 20.0

# Groq's free tier caps this model at a modest TOKENS-per-minute budget
# (observed: 8000 TPM for openai/gpt-oss-20b) shared across every request
# in that minute, not a per-request cap -- verified empirically: firing
# MAX_CONCURRENT_CALLS requests each reserving max_completion_tokens=8000
# instantly 429'd almost all of them, because Groq appears to check the
# REQUESTED budget (not actual usage) against the remaining pool at
# request time. Keeping this per-call reservation small is what lets many
# concurrent small calls fit where one large one wouldn't.
MAX_COMPLETION_TOKENS_PER_CALL = 700

# Up to two retries on a 429 (three attempts total), waiting however long
# Groq's own response says the budget needs to refill (see
# _seconds_until_reset) rather than a blind guess -- capped so one slow
# theme can't drag the whole /insights request out indefinitely. A small
# random jitter is added to each wait: MAX_CONCURRENT_CALLS threads that
# all got 429'd in the same instant would otherwise all compute the same
# wait and retry in the same instant too, colliding again -- observed
# empirically on a real 19-theme batch, where several retries landed in
# the same ~100ms window and re-exhausted the budget together.
MAX_RATE_LIMIT_WAIT_SECONDS = 20.0
MAX_RETRY_JITTER_SECONDS = 2.0
MAX_ATTEMPTS = 3

_RESET_DURATION_RE = re.compile(r"(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>[\d.]+)s)?")

# How many real example quotes (spread across different clusters) to show
# the model up front in EVERY per-theme call, so it can infer the domain
# before judging that one theme -- without this, nothing tells a call
# about theme #7 that "this is movie reviews, not support tickets".
MAX_CONTEXT_QUOTES = 15

# Reviews actually sent for the one theme being judged. Uncapped would mean
# "read every review" literally always holds; capped here only so a
# pathologically huge single cluster (thousands of near-identical reviews)
# can't blow a single call's token budget -- for the realistic batch sizes
# this feature targets, most clusters are well under this, so in practice
# the model reads the WHOLE category, not a sample of it.
MAX_REVIEWS_PER_CALL = 40
MAX_REVIEW_CHARS_PER_CALL = 6000

# Per-theme calls run concurrently (they're independent, I/O-bound HTTP
# requests) so a batch with many themes doesn't take one-call-worth of
# latency times the theme count. Capped modestly to stay under Groq's
# free-tier per-minute rate limit rather than firing 50 requests at once.
MAX_CONCURRENT_CALLS = 6

SYSTEM_PROMPT = (
    "You are triaging ONE category of customer feedback (reviews, tickets, "
    "or comments -- you don't know which yet) that an offline algorithm "
    "already clustered together. You will see `context_quotes` -- a few "
    "real quotes sampled from OTHER categories in the same batch, just so "
    "you can infer what is actually being reviewed (a software product, a "
    "movie, a restaurant, a physical product, a service, anything) before "
    "judging this one. Then you will see `review_count` (how many reviews "
    "are actually in this category -- may be more than the quotes shown, "
    "if the category is very large) and `reviews`, which is EVERY review "
    "in this category, or a large representative sample if there were too "
    "many to include. Read all of them -- your summary must reflect the "
    "whole category, not just one or two of the quotes in it.\n\n"
    "Using ONLY what you were given (never invent a fact, number, or quote "
    "that isn't there), decide:\n"
    "- `label`: a short (2-5 word), specific, human-readable name for what "
    "this category is actually about -- replace the crude auto-generated "
    "`current_label`, which is often just the most statistically "
    "distinctive word, not a good name.\n"
    "- `summary`: 1-2 sentences on the root cause (kind=\"negative\") or "
    "what's being praised (kind=\"positive\"), synthesized across ALL the "
    "reviews shown -- not just the first one -- in plain English suited to "
    "the domain you inferred. If the reviews describe several distinct "
    "complaints, name the common thread or the most frequent one, don't "
    "just restate a single example.\n"
    "- for kind=\"negative\" categories only: `critical` (true/false, "
    "serious impact regardless of volume) and `urgent` (true/false, needs "
    "attention soon in whatever sense fits this domain -- not always "
    "\"right now\"), calibrated to the domain, not to a generic software-"
    "support-ticket assumption. A `rule_based_critical_guess`/"
    "`rule_based_urgent_guess` are given too (tuned for SaaS support "
    "tickets specifically) -- treat them as weak hints, not answers.\n"
    "- for kind=\"negative\" categories only: `action`: ONE concrete, "
    "domain-appropriate next step grounded in what the reviews actually "
    "describe (a code fix for a software bug, a note for a filmmaker/chef/"
    "manufacturer on future work, a direct customer response, whatever "
    "actually fits -- never generic \"investigate and resolve\" filler). "
    "If the reviews don't actually describe an actionable problem (e.g. "
    "they read as praise despite being on the negative side -- a "
    "classifier quirk you should just note, not paper over), set `action` "
    "to null rather than inventing a fix for something that isn't broken.\n\n"
    'Respond with ONLY a JSON object of the exact shape {"label": '
    '"<string>", "summary": "<string>", "critical": <bool or null>, '
    '"urgent": <bool or null>, "action": "<string or null>"}, no '
    "surrounding prose. For kind=\"positive\" categories, set critical, "
    "urgent and action to null."
)


def _context_quotes(facts: InsightsFacts, exclude_id: int) -> list[str]:
    """One real quote per OTHER theme (negative themes first), capped at
    MAX_CONTEXT_QUOTES -- enough spread across different categories for the
    model to infer the domain without ballooning any one call.
    """
    quotes = []
    for theme in (*facts.negative_themes, *facts.appreciation_points):
        if theme.id != exclude_id and theme.examples:
            quotes.append(theme.examples[0])
    return quotes[:MAX_CONTEXT_QUOTES]


def _reviews_for_call(theme: Theme) -> list[str]:
    """As many of `theme.all_texts` as fit under the per-call budget --
    literally all of them for the vast majority of realistic clusters.
    """
    reviews: list[str] = []
    total_chars = 0
    for text in theme.all_texts[:MAX_REVIEWS_PER_CALL]:
        total_chars += len(text)
        if total_chars > MAX_REVIEW_CHARS_PER_CALL and reviews:
            break
        reviews.append(text)
    return reviews


def _theme_payload(theme: Theme, kind: str, facts: InsightsFacts) -> dict:
    return {
        "context_quotes": _context_quotes(facts, exclude_id=theme.id),
        "kind": kind,
        "current_label": theme.label,
        "review_count": theme.count,
        "pct_of_label": round(theme.pct_of_label * 100, 1),
        "pct_of_total": round(theme.pct_of_total * 100, 1),
        "rule_based_critical_guess": theme.critical if kind == "negative" else None,
        "rule_based_urgent_guess": theme.urgent if kind == "negative" else None,
        "reviews": _reviews_for_call(theme),
    }


def _is_configured() -> bool:
    return bool(GROQ_API_KEY)


def _seconds_until_reset(response: httpx.Response) -> float | None:
    """How long to wait before this call's token budget has room again.

    Prefers the standard `retry-after` header; falls back to Groq's own
    `x-ratelimit-reset-tokens` (format like "17.43s" or "10m4.8s"), which is
    what's actually present on a Groq 429 in practice. Returns None if
    neither header is present or parseable.
    """
    retry_after = response.headers.get("retry-after")
    if retry_after:
        try:
            return float(retry_after)
        except ValueError:
            pass

    reset = response.headers.get("x-ratelimit-reset-tokens") or response.headers.get(
        "x-ratelimit-reset-requests"
    )
    if not reset:
        return None
    match = _RESET_DURATION_RE.fullmatch(reset.strip())
    if not match or not match.group(0):
        return None
    hours = float(match.group("h") or 0)
    minutes = float(match.group("m") or 0)
    seconds = float(match.group("s") or 0)
    return hours * 3600 + minutes * 60 + seconds


def _call_groq(payload: dict) -> httpx.Response:
    return httpx.post(
        f"{GROQ_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": GROQ_MODEL,
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
            # Groq's gpt-oss models are reasoning models: with no cap, they
            # can spend the entire completion budget on internal reasoning
            # and return empty content, which fails Groq's own JSON-mode
            # validation with a 400 -- verified empirically. Low reasoning
            # effort + a small explicit token cap leaves room for the
            # actual JSON answer while keeping this one call's share of
            # the shared per-minute token budget small (see
            # MAX_COMPLETION_TOKENS_PER_CALL's own comment).
            "reasoning_effort": "low",
            "max_completion_tokens": MAX_COMPLETION_TOKENS_PER_CALL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload)},
            ],
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


def _polish_one(theme: Theme, kind: str, facts: InsightsFacts) -> dict | None:
    """One chat-completion call judging a single theme. Returns a patch
    dict ({"label", "summary", "critical", "urgent", "action"}) or None on
    any failure -- network, HTTP, JSON, or a malformed response all simply
    mean this one theme keeps its rule-based fallback text.

    Retries up to MAX_ATTEMPTS-1 times on a 429 (shared per-minute token
    budget exceeded by other concurrent theme calls), waiting however long
    Groq says the budget needs to refill plus a little random jitter (so
    several threads 429'd in the same instant don't all retry in the same
    instant too) -- capped at MAX_RATE_LIMIT_WAIT_SECONDS so one slow theme
    can't drag the whole /insights request out indefinitely.
    """
    payload = _theme_payload(theme, kind, facts)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = _call_groq(payload)
            if response.status_code == 429 and attempt < MAX_ATTEMPTS:
                wait = _seconds_until_reset(response)
                if wait is not None:
                    jittered = min(wait, MAX_RATE_LIMIT_WAIT_SECONDS) + random.uniform(0, MAX_RETRY_JITTER_SECONDS)
                    time.sleep(jittered)
                    continue
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            item = json.loads(content)
            return {
                "label": item.get("label"),
                "summary": item.get("summary"),
                "critical": item.get("critical"),
                "urgent": item.get("urgent"),
                "action": item.get("action"),
            }
        except Exception:  # noqa: BLE001 -- network/HTTP/JSON/shape failures all degrade the same way
            logger.warning(
                "LLM polish call failed for theme id=%s (attempt %d); keeping offline fallback text.",
                theme.id,
                attempt,
                exc_info=True,
            )
            return None
    return None  # unreachable (the loop above always returns), kept for clarity


def polish(facts: InsightsFacts) -> dict[int, dict] | None:
    """Ask the configured LLM to re-label and re-prioritize `facts`'s
    themes, one call per theme, run concurrently.

    Returns a mapping of theme id -> {"label", "summary", "critical",
    "urgent", "action"} (any of which may be absent/None) for whichever
    themes succeeded -- a theme whose call failed is simply absent, and the
    caller keeps its deterministic, rule-based fallback unchanged for that
    one theme. Returns None only if no key is configured or there was
    nothing to polish at all.
    """
    if not _is_configured():
        return None

    themes = [
        *((t, "negative") for t in facts.negative_themes),
        *((t, "positive") for t in facts.appreciation_points),
    ]
    if not themes:
        return None

    result: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_CALLS) as pool:
        futures = {pool.submit(_polish_one, theme, kind, facts): theme.id for theme, kind in themes}
        for future in as_completed(futures):
            theme_id = futures[future]
            patch = future.result()
            if patch is not None:
                result[theme_id] = patch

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
