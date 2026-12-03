"""Tests for the Insights report: theme extraction (backend/insights.py) and
the /api/v1/insights endpoint, including the 2x2 priority grid and the
AI-polish on/off paths.

Theme extraction tests use plain dicts directly -- no model inference, no
TestClient -- since backend/insights.py is pure and has no FastAPI/pydantic
dependency, by design.
"""

from __future__ import annotations

import json

import pytest

from backend import insights, llm_polish

INSIGHTS_URL = "/api/v1/insights"


def _item(text, label, confidence=0.9):
    return {"text": text, "label": label, "confidence": confidence}


# ---------------------------------------------------------------------------
# backend.insights.extract_themes / build_insights
# ---------------------------------------------------------------------------
def test_extract_themes_empty_subset_returns_empty_list():
    items = [_item("great service", "Positive")]
    assert insights.extract_themes(items, "Negative", max_themes=10) == []


def test_extract_themes_single_item_is_its_own_theme():
    items = [_item("the shipping was a little slower than expected", "Negative", 0.8)]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert len(themes) == 1
    assert themes[0].count == 1
    assert themes[0].pct_of_label == 1.0
    # no urgent/critical keyword, no volume signal -> low priority
    assert themes[0].critical is False
    assert themes[0].urgent is False
    assert themes[0].quadrant == insights.QUADRANT_LOW_PRIORITY
    assert themes[0].action is not None


def test_extract_themes_single_item_with_urgent_keyword_is_urgent_quadrant():
    # A single ticket mentioning a time-pressure keyword is urgent regardless
    # of volume -- one "app crashed" report shouldn't wait for a pattern.
    items = [_item("the app crashed during checkout", "Negative", 0.95)]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert themes[0].urgent is True
    assert themes[0].quadrant in {insights.QUADRANT_URGENT_MINOR, insights.QUADRANT_CRITICAL_URGENT}


def test_extract_themes_single_item_with_critical_keyword_is_critical():
    items = [_item("I think this was fraud on my account", "Negative", 0.95)]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert themes[0].critical is True
    assert themes[0].quadrant in {insights.QUADRANT_CRITICAL_NOT_URGENT, insights.QUADRANT_CRITICAL_URGENT}


def test_extract_themes_clusters_by_dominant_term():
    items = [
        _item("the app crashed on checkout", "Negative"),
        _item("app crashed again during checkout", "Negative"),
        _item("checkout keeps crashing for me", "Negative"),
        _item("shipping was late this time", "Negative"),
        _item("absolutely love the new design", "Positive"),
    ]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert themes  # at least one theme found
    total_count = sum(t.count for t in themes)
    assert total_count == 4  # all 4 negative tickets land in some theme
    for theme in themes:
        assert theme.quadrant in {
            insights.QUADRANT_CRITICAL_URGENT,
            insights.QUADRANT_CRITICAL_NOT_URGENT,
            insights.QUADRANT_URGENT_MINOR,
            insights.QUADRANT_LOW_PRIORITY,
        }
        assert theme.summary
        assert theme.action
        assert 0 < len(theme.examples) <= 3


def test_crash_tickets_cluster_together_despite_different_verb_tense():
    # Regression check for the stemming fix: "crashed"/"crashing" must
    # collide into the same theme, not fragment into three singleton themes.
    items = [
        _item("the app crashed during checkout again", "Negative"),
        _item("checkout keeps crashing on my phone", "Negative"),
        _item("the checkout page crashes every single time", "Negative"),
    ]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert len(themes) == 1
    assert themes[0].count == 3


def test_no_bigram_splices_across_sentence_boundary():
    # Regression check: "...never arrives. Extremely frustrating" must NOT
    # produce the nonsense bigram "arrives extremely".
    items = [
        _item("I can't log in and the password reset email never arrives. Extremely frustrating.", "Negative"),
        _item("Something else entirely unrelated to logging in.", "Negative"),
    ]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    for theme in themes:
        assert "arrives extremely" not in theme.label.lower()


def test_critical_keyword_forces_critical_regardless_of_frequency():
    items = [
        _item("I was scammed and this looks like fraud on my card", "Negative"),
        *[_item(f"minor complaint number {i}", "Negative") for i in range(9)],
    ]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    # The fraud ticket is the one that doesn't cluster with the 9 identical
    # "minor complaint" tickets -- its dominant TF-IDF term might not
    # literally be "fraud"/"scam" (e.g. "card"), but the keyword match runs
    # against the whole cluster's text, not just the display label.
    fraud_theme = next(t for t in themes if t.count == 1)
    assert fraud_theme.critical is True


def test_high_frequency_theme_escalates_to_critical_without_keyword():
    # 6/10 = 60% of negative tickets share a theme with no critical keyword.
    items = [_item("the onboarding flow is confusing", "Negative") for _ in range(6)]
    items += [_item(f"other complaint {i}", "Negative") for i in range(4)]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    onboarding_theme = next(t for t in themes if "onboard" in t.label or "confus" in t.label)
    assert onboarding_theme.critical is True


def test_small_batch_trivial_share_does_not_force_critical():
    # Regression check: with only 4 negative tickets, a singleton theme is
    # trivially 25% of the label -- that must NOT alone satisfy the 20%
    # frequency threshold (count must also be >= 2, a real repeated pattern).
    items = [
        _item("the shipping was a bit slow", "Negative"),
        _item("the packaging could be better", "Negative"),
        _item("instructions were unclear", "Negative"),
        _item("color was slightly off", "Negative"),
    ]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert all(not t.critical for t in themes), [
        (t.label, t.count, t.pct_of_label) for t in themes
    ]


def test_build_insights_buckets_and_totals():
    items = [
        _item("I was charged twice this month", "Negative"),
        _item("the app crashed during checkout", "Negative"),
        _item("shipping was a bit slow", "Negative"),
        _item("your support team is fantastic", "Positive"),
        _item("love the new dashboard design", "Positive"),
    ]
    facts = insights.build_insights(items)
    assert facts.negative_total == 3
    assert facts.positive_total == 2
    assert facts.negative_themes
    assert facts.appreciation_points
    # Every theme in any quadrant section must also appear in negative_themes.
    negative_ids = {t.id for t in facts.negative_themes}
    sections = insights.bucket_by_quadrant(facts.negative_themes)
    all_sectioned = [t for themes in sections.values() for t in themes]
    for theme in all_sectioned:
        assert theme.id in negative_ids
    # Every negative theme lands in exactly one of the four sections.
    assert len(all_sectioned) == len(facts.negative_themes)
    # Theme ids are unique across negative + positive so an LLM response can
    # address any theme by a flat id.
    all_ids = [t.id for t in facts.negative_themes] + [t.id for t in facts.appreciation_points]
    assert len(all_ids) == len(set(all_ids))
    # pct_of_total is computed against BOTH labels combined (5 total here).
    for theme in (*facts.negative_themes, *facts.appreciation_points):
        assert theme.pct_of_total == round(theme.count / 5, 4)


def test_build_insights_handles_all_positive_batch():
    items = [_item("wonderful, thank you", "Positive") for _ in range(3)]
    facts = insights.build_insights(items)
    assert facts.negative_total == 0
    assert facts.negative_themes == []
    sections = insights.bucket_by_quadrant(facts.negative_themes)
    assert all(themes == [] for themes in sections.values())
    assert facts.appreciation_points  # positive side still populated


def test_build_insights_scales_to_large_batch_via_kmeans_path():
    # Forces the MiniBatchKMeans branch (extract_themes switches above
    # SIMILARITY_CLUSTER_MAX_DOCS) -- this must not crash or hang, and must
    # still produce sensible, bucketed output.
    small_n = insights.SIMILARITY_CLUSTER_MAX_DOCS + 50
    items = [_item("the app crashed during checkout", "Negative") for _ in range(small_n // 2)]
    items += [_item("shipping was a bit slow this time", "Negative") for _ in range(small_n // 2)]
    items += [_item("absolutely love the new dashboard", "Positive") for _ in range(5)]
    facts = insights.build_insights(items)
    assert facts.negative_total == small_n
    assert facts.negative_themes
    assert sum(t.count for t in facts.negative_themes) <= small_n


# ---------------------------------------------------------------------------
# POST /api/v1/insights -- offline fallback path (no GROQ_API_KEY)
# ---------------------------------------------------------------------------
def test_insights_endpoint_offline_fallback(client, monkeypatch):
    monkeypatch.setattr(llm_polish, "_is_configured", lambda: False)

    response = client.post(
        INSIGHTS_URL,
        json={
            "results": [
                {"text": "the app crashed on checkout", "label": "Negative", "label_id": 0, "confidence": 0.95},
                {"text": "shipping was late", "label": "Negative", "label_id": 0, "confidence": 0.8},
                {"text": "fantastic support, thank you", "label": "Positive", "label_id": 1, "confidence": 0.97},
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ai_polished"] is False
    assert body["negative_total"] == 2
    assert body["positive_total"] == 1
    assert body["negative_themes"]
    assert body["appreciation_points"]
    for theme in body["negative_themes"]:
        assert theme["summary"]
        assert theme["action"]
        assert theme["quadrant"] in {
            "critical_urgent",
            "critical_not_urgent",
            "urgent_minor",
            "low_priority",
        }
        assert "pct_of_total" in theme


# ---------------------------------------------------------------------------
# POST /api/v1/insights -- AI-polished path (mocked LLM response)
# ---------------------------------------------------------------------------
def test_insights_endpoint_applies_polish_when_available(client, monkeypatch):
    def fake_polish(facts):
        return {theme.id: {"summary": "POLISHED SUMMARY", "action": "POLISHED ACTION"} for theme in facts.negative_themes}

    monkeypatch.setattr(llm_polish, "polish", fake_polish)

    response = client.post(
        INSIGHTS_URL,
        json={
            "results": [
                {"text": "the app crashed on checkout", "label": "Negative", "label_id": 0, "confidence": 0.95},
                {"text": "fantastic support", "label": "Positive", "label_id": 1, "confidence": 0.97},
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ai_polished"] is True
    assert body["negative_themes"][0]["summary"] == "POLISHED SUMMARY"
    assert body["negative_themes"][0]["action"] == "POLISHED ACTION"


def test_apply_polish_overrides_label_and_requadrants():
    # Simulates the real scenario this feature exists for: a movie-review
    # theme the rule-based SaaS-keyword pass has no way to flag (no
    # "refund"/"outage"/"crash" keyword, low frequency) gets a real label
    # and an upgraded critical/urgent judgment from the LLM, grounded in
    # its actual quotes -- apply_polish must both rename it AND move it
    # into the correct quadrant.
    items = [_item("The third act pacing completely fell apart and ruined the ending for me.", "Negative", 0.9)]
    facts = insights.build_insights(items)
    theme = facts.negative_themes[0]
    assert theme.quadrant == insights.QUADRANT_LOW_PRIORITY  # no SaaS keyword matches this

    polished = {
        theme.id: {
            "label": "Weak third-act pacing",
            "summary": "The film's final act rushes its resolution, undercutting the ending.",
            "critical": True,
            "urgent": False,
            "action": "Note for the editing team: the third act needs more room to breathe in a future cut.",
        }
    }
    llm_polish.apply_polish(facts, polished)

    assert theme.label == "Weak third-act pacing"
    assert theme.critical is True
    assert theme.urgent is False
    assert theme.quadrant == insights.QUADRANT_CRITICAL_NOT_URGENT

    sections = insights.bucket_by_quadrant(facts.negative_themes)
    assert theme in sections[insights.QUADRANT_CRITICAL_NOT_URGENT]
    assert theme not in sections[insights.QUADRANT_LOW_PRIORITY]


def test_apply_polish_replaces_stale_action_when_llm_declines_one():
    # If the LLM relabels a theme but returns action=null (it judged there's
    # nothing to act on -- e.g. a misclassified-negative review that reads
    # as praise), the OLD keyword-template action text must not survive
    # unchanged next to the new label/summary -- that clash is exactly the
    # inconsistency found when testing against real movie reviews.
    items = [_item("I want to watch this again immediately, it was so much fun!", "Negative", 0.6)]
    facts = insights.build_insights(items)
    theme = facts.negative_themes[0]
    old_action = theme.action

    polished = {
        theme.id: {
            "label": "Instant rewatch appeal",
            "summary": "The viewer loved it enough to want to rewatch it right away.",
            "critical": False,
            "urgent": False,
            "action": None,
        }
    }
    llm_polish.apply_polish(facts, polished)

    assert theme.label == "Instant rewatch appeal"
    assert theme.action != old_action
    assert "investigate and resolve" not in theme.action.lower()


def test_insights_endpoint_requadrants_after_polish(client, monkeypatch):
    """End-to-end: the LLM reclassifying a theme must move it to the
    corresponding section in the actual HTTP response, not just mutate the
    Theme object in isolation.
    """

    def fake_polish(facts):
        theme = facts.negative_themes[0]
        assert theme.quadrant == "low_priority"
        return {
            theme.id: {
                "label": "Confusing plot twist",
                "summary": "Viewers found the climax hard to follow.",
                "critical": True,
                "urgent": True,
                "action": "Lesson for future scripts: clarify the climax's motivation earlier.",
            }
        }

    monkeypatch.setattr(llm_polish, "polish", fake_polish)

    response = client.post(
        INSIGHTS_URL,
        json={
            "results": [
                {
                    "text": "The ending made no sense and the twist felt completely unearned.",
                    "label": "Negative",
                    "label_id": 0,
                    "confidence": 0.9,
                }
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ai_polished"] is True
    assert len(body["critical_urgent"]) == 1
    assert body["critical_urgent"][0]["label"] == "Confusing plot twist"
    assert body["low_priority"] == []


def test_insights_endpoint_falls_back_when_polish_raises(client, monkeypatch):
    def broken_polish(facts):
        raise RuntimeError("network exploded")

    monkeypatch.setattr(llm_polish, "polish", broken_polish)

    response = client.post(
        INSIGHTS_URL,
        json={
            "results": [
                {"text": "the app crashed on checkout", "label": "Negative", "label_id": 0, "confidence": 0.95},
            ]
        },
    )
    assert response.status_code == 200
    assert response.json()["ai_polished"] is False


# ---------------------------------------------------------------------------
# Per-theme "read every review in the category" mechanics
# ---------------------------------------------------------------------------
def test_extract_themes_all_texts_includes_every_cluster_member():
    # The displayed `examples` stay capped for the UI, but `all_texts` (used
    # only by llm_polish, never serialized) must carry every single review
    # that landed in the cluster, not just the first few.
    items = [_item(f"the app crashed during checkout attempt number {i}", "Negative") for i in range(10)]
    themes = insights.extract_themes(items, "Negative", max_themes=10)
    assert len(themes) == 1
    assert len(themes[0].examples) <= 3
    assert len(themes[0].all_texts) == 10
    assert set(themes[0].all_texts) == {item["text"] for item in items}


def test_reviews_for_call_caps_by_count_and_char_budget():
    theme = insights.Theme(
        id=0, label="x", count=3, pct_of_label=1.0, pct_of_total=1.0, avg_confidence=0.9,
        all_texts=["short one", "short two", "x" * (llm_polish.MAX_REVIEW_CHARS_PER_CALL + 1)],
    )
    reviews = llm_polish._reviews_for_call(theme)
    # Both short reviews fit; the oversized third is dropped once the
    # budget is already exceeded by what's been included so far, rather
    # than returning zero reviews.
    assert reviews[:2] == ["short one", "short two"]

    many = insights.Theme(
        id=1, label="y", count=100, pct_of_label=1.0, pct_of_total=1.0, avg_confidence=0.9,
        all_texts=[f"review {i}" for i in range(100)],
    )
    assert len(llm_polish._reviews_for_call(many)) <= llm_polish.MAX_REVIEWS_PER_CALL


def test_context_quotes_excludes_the_theme_being_judged():
    items = [
        _item("the app crashed during checkout", "Negative"),
        _item("shipping was slow this time", "Negative"),
        _item("fantastic onboarding experience", "Positive"),
    ]
    facts = insights.build_insights(items)
    target = facts.negative_themes[0]
    quotes = llm_polish._context_quotes(facts, exclude_id=target.id)
    assert target.examples[0] not in quotes


def test_seconds_until_reset_parses_groq_header_formats():
    import httpx as _httpx

    def resp(headers):
        return _httpx.Response(429, headers=headers, request=_httpx.Request("POST", "http://x"))

    assert llm_polish._seconds_until_reset(resp({"x-ratelimit-reset-tokens": "17.43s"})) == pytest.approx(17.43)
    assert llm_polish._seconds_until_reset(resp({"x-ratelimit-reset-tokens": "10m4.8s"})) == pytest.approx(604.8)
    assert llm_polish._seconds_until_reset(resp({"retry-after": "5"})) == pytest.approx(5.0)
    assert llm_polish._seconds_until_reset(resp({})) is None


def test_polish_one_retries_once_after_429_then_succeeds(monkeypatch):
    import httpx as _httpx

    items = [_item("the app crashed during checkout", "Negative")]
    facts = insights.build_insights(items)
    theme = facts.negative_themes[0]

    rate_limited = _httpx.Response(
        429,
        headers={"x-ratelimit-reset-tokens": "0.01s"},
        request=_httpx.Request("POST", "http://x"),
    )
    success = _httpx.Response(
        200,
        json={
            "choices": [
                {"message": {"content": json.dumps({"label": "Checkout crash", "summary": "s", "critical": True, "urgent": True, "action": "fix it"})}}
            ]
        },
        request=_httpx.Request("POST", "http://x"),
    )
    calls = iter([rate_limited, success])
    monkeypatch.setattr(llm_polish, "_call_groq", lambda payload: next(calls))

    patch = llm_polish._polish_one(theme, "negative", facts)
    assert patch is not None
    assert patch["label"] == "Checkout crash"


def test_polish_aggregates_concurrent_per_theme_calls(monkeypatch):
    items = [
        _item("the app crashed during checkout", "Negative"),
        _item("shipping was slow this time", "Negative"),
        _item("fantastic onboarding experience", "Positive"),
    ]
    facts = insights.build_insights(items)

    def fake_polish_one(theme, kind, facts_arg):
        if theme.id == facts.negative_themes[0].id:
            return None  # simulate one theme's call failing
        return {"label": f"polished-{theme.id}", "summary": "s", "critical": None, "urgent": None, "action": None}

    # Don't rely on whether a real GROQ_API_KEY happens to be set in this
    # environment's backend/.env -- force the "configured" branch directly.
    monkeypatch.setattr(llm_polish, "_is_configured", lambda: True)
    monkeypatch.setattr(llm_polish, "_polish_one", fake_polish_one)
    result = llm_polish.polish(facts)

    failed_id = facts.negative_themes[0].id
    assert failed_id not in result  # failed call is simply absent, not a total failure
    other_ids = {t.id for t in (*facts.negative_themes, *facts.appreciation_points)} - {failed_id}
    for theme_id in other_ids:
        assert result[theme_id]["label"] == f"polished-{theme_id}"
