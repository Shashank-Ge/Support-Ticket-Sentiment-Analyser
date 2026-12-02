"""Tests for the Insights report: theme extraction (backend/insights.py) and
the /api/v1/insights endpoint, including the 2x2 priority grid and the
AI-polish on/off paths.

Theme extraction tests use plain dicts directly -- no model inference, no
TestClient -- since backend/insights.py is pure and has no FastAPI/pydantic
dependency, by design.
"""

from __future__ import annotations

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
    all_sectioned = [
        *facts.critical_urgent,
        *facts.critical_not_urgent,
        *facts.urgent_minor,
        *facts.low_priority,
    ]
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
    assert facts.critical_urgent == []
    assert facts.critical_not_urgent == []
    assert facts.urgent_minor == []
    assert facts.low_priority == []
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
