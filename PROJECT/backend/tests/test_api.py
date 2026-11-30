"""API contract tests (PRD G3).

These assert the HTTP contract from PRD section 8 -- status codes and response
shapes -- rather than model quality. Accuracy is measured by the training
scripts against the dev split; what these tests protect is the layer the
frontend talks to, where a renamed field breaks the UI silently.

TF-IDF is used for the prediction tests rather than BERT, deliberately: the
baseline trains in 20 seconds and is always present, whereas BERT fine-tuning
takes about an hour, so BERT-dependent tests would be flaky during development.
The BERT tests below skip rather than fail while its weights are missing.

Run from the PROJECT directory:
    .venv/Scripts/python.exe -m pytest backend/tests/ -v
"""

from __future__ import annotations

import pytest

from backend.config import MAX_BATCH_SIZE

PREDICT_URL = "/api/v1/predict"
BATCH_URL = "/api/v1/batch"

# Unambiguously-signed sentences, so an assertion on the label is a fair test
# of the model rather than a coin flip on a genuinely borderline sentence.
CLEARLY_POSITIVE = "This is absolutely wonderful and I love it so much!"
CLEARLY_NEGATIVE = "This is terrible, awful and a complete waste of money."


# ---------------------------------------------------------------------------
# GET /api/v1/health
# ---------------------------------------------------------------------------
def test_health_returns_expected_shape(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "healthy"
    assert body["version"] == "1.0.0"
    # Asserting the type, not the value: whether BERT is loaded depends on
    # whether training has finished, which is not this test's business.
    assert isinstance(body["bert_model_loaded"], bool)
    assert isinstance(body["tfidf_model_loaded"], bool)


# ---------------------------------------------------------------------------
# POST /api/v1/predict
# ---------------------------------------------------------------------------
def test_predict_tfidf_returns_full_contract(client, tfidf_available):
    if not tfidf_available:
        pytest.skip("TF-IDF pipeline not trained; run backend.training.train_tfidf")

    response = client.post(
        PREDICT_URL, json={"text": CLEARLY_NEGATIVE, "model": "tfidf"}
    )
    assert response.status_code == 200

    body = response.json()
    # Every field the PRD's example response specifies must be present.
    assert set(body) == {
        "text",
        "label",
        "label_id",
        "confidence",
        "model_used",
        "processing_time_ms",
    }
    assert body["text"] == CLEARLY_NEGATIVE
    assert body["model_used"] == "tfidf"
    assert body["label"] in {"Positive", "Negative"}
    # label and label_id must agree. They are produced from the same source in
    # label_to_name(), and this is the test that keeps them that way.
    assert body["label_id"] == (1 if body["label"] == "Positive" else 0)
    # Confidence is the winning class probability in a 2-class problem, so it
    # cannot be below 0.5 -- a value under it would mean the losing label was
    # returned.
    assert 0.5 <= body["confidence"] <= 1.0
    assert body["processing_time_ms"] >= 0


def test_predict_tfidf_gets_obvious_sentiment_right(client, tfidf_available):
    """A sanity check on the trained artifact, not a benchmark.

    If this fails, the labels are inverted somewhere between the dataset and
    the API -- the single most damaging bug this project could ship, and one
    that leaves accuracy metrics looking perfectly fine.
    """
    if not tfidf_available:
        pytest.skip("TF-IDF pipeline not trained; run backend.training.train_tfidf")

    positive = client.post(PREDICT_URL, json={"text": CLEARLY_POSITIVE, "model": "tfidf"})
    negative = client.post(PREDICT_URL, json={"text": CLEARLY_NEGATIVE, "model": "tfidf"})
    assert positive.json()["label"] == "Positive"
    assert negative.json()["label"] == "Negative"


def test_predict_empty_text_returns_400(client):
    """PRD section 8.3: empty or invalid input text -> 400."""
    response = client.post(PREDICT_URL, json={"text": "", "model": "tfidf"})
    assert response.status_code == 400
    assert "detail" in response.json()


def test_predict_whitespace_only_text_returns_400(client):
    """Whitespace is the case `min_length=1` alone would wrongly accept."""
    response = client.post(PREDICT_URL, json={"text": "    \n\t  ", "model": "tfidf"})
    assert response.status_code == 400


def test_predict_without_model_field_defaults_to_bert(client):
    """`model` is optional and defaults to "bert" (the project's headline model).

    So this request is always *valid*: it returns 200 when BERT is loaded, or
    the documented 503 while fine-tuning is still running. What must never
    happen is a 422 -- that would mean the field had silently become required
    and every client omitting it would break.
    """
    response = client.post(PREDICT_URL, json={"text": CLEARLY_POSITIVE})
    assert response.status_code in {200, 503}
    if response.status_code == 200:
        assert response.json()["model_used"] == "bert"


def test_predict_unknown_model_returns_422(client):
    """An unrecognised model name is a body-validation failure (PRD: 422)."""
    response = client.post(
        PREDICT_URL, json={"text": CLEARLY_POSITIVE, "model": "logistic-regression"}
    )
    assert response.status_code == 422


def test_predict_both_compares_available_models(client, tfidf_available):
    """`model="both"` returns the comparison shape, degrading if BERT is absent."""
    if not tfidf_available:
        pytest.skip("TF-IDF pipeline not trained; run backend.training.train_tfidf")

    response = client.post(PREDICT_URL, json={"text": CLEARLY_NEGATIVE, "model": "both"})
    assert response.status_code == 200

    body = response.json()
    assert body["model_used"] == "both"
    # TF-IDF is loaded, so it must have answered regardless of BERT's state.
    assert "tfidf" in body["predictions"]
    assert body["predictions"]["tfidf"]["label"] in {"Positive", "Negative"}

    if "bert" in body["predictions"]:
        # Two models answered, so `agreement` is a meaningful claim.
        assert isinstance(body["agreement"], bool)
    else:
        # Only one answered: agreement is None and BERT is named as unavailable.
        assert body["agreement"] is None
        assert "bert" in body["unavailable"]


# ---------------------------------------------------------------------------
# POST /api/v1/batch
# ---------------------------------------------------------------------------
def test_batch_summary_counts_are_correct(client, tfidf_available):
    if not tfidf_available:
        pytest.skip("TF-IDF pipeline not trained; run backend.training.train_tfidf")

    texts = [CLEARLY_POSITIVE, CLEARLY_NEGATIVE, "Fantastic, exactly what I wanted!"]
    response = client.post(BATCH_URL, json={"texts": texts, "model": "tfidf"})
    assert response.status_code == 200

    body = response.json()
    assert len(body["results"]) == len(texts)
    assert body["model_used"] == "tfidf"

    summary = body["summary"]
    assert summary["total"] == 3
    # The counts must be derived from the actual results, not assumed, so this
    # test checks internal consistency rather than restating the model's output.
    expected_positive = sum(1 for r in body["results"] if r["label"] == "Positive")
    assert summary["positive_count"] == expected_positive
    assert summary["negative_count"] == 3 - expected_positive
    assert summary["positive_count"] + summary["negative_count"] == summary["total"]
    assert summary["positive_percentage"] == pytest.approx(
        round(100 * expected_positive / 3, 1)
    )
    # Results must stay aligned with the submitted order, which is what lets a
    # client zip them back against its own input.
    assert [r["text"] for r in body["results"]] == texts


def test_batch_over_limit_is_rejected(client):
    """PRD section 7.3 caps a batch at 100 texts."""
    response = client.post(
        BATCH_URL, json={"texts": ["ok"] * (MAX_BATCH_SIZE + 1), "model": "tfidf"}
    )
    # The schema's max_length makes this a body-validation failure (422). The
    # PRD's table lists "400/422" for this case; either satisfies the contract.
    assert response.status_code in {400, 422}


def test_batch_at_limit_is_accepted(client, tfidf_available):
    """The boundary itself must be allowed -- exactly 100 is within the cap.

    Off-by-one on a documented limit is the classic bug here, so the limit and
    limit+1 are both tested.
    """
    if not tfidf_available:
        pytest.skip("TF-IDF pipeline not trained; run backend.training.train_tfidf")

    response = client.post(
        BATCH_URL, json={"texts": [CLEARLY_POSITIVE] * MAX_BATCH_SIZE, "model": "tfidf"}
    )
    assert response.status_code == 200
    assert response.json()["summary"]["total"] == MAX_BATCH_SIZE


def test_batch_empty_list_is_rejected(client):
    response = client.post(BATCH_URL, json={"texts": [], "model": "tfidf"})
    assert response.status_code in {400, 422}


# ---------------------------------------------------------------------------
# GET /api/v1/metrics
# ---------------------------------------------------------------------------
def test_metrics_returns_200_and_known_keys(client):
    """Must work even while BERT's half of the report is missing."""
    response = client.get("/api/v1/metrics")
    assert response.status_code == 200

    body = response.json()
    assert set(body) == {"bert", "tfidf_baseline", "improvement"}

    if body["tfidf_baseline"] is not None:
        baseline = body["tfidf_baseline"]
        for field in ("accuracy", "f1_score", "precision", "recall"):
            assert 0.0 <= baseline[field] <= 1.0
        assert "SST-2" in baseline["evaluation_set"]

    # `improvement` is only meaningful when both models have been measured.
    if body["bert"] is None or body["tfidf_baseline"] is None:
        assert body["improvement"] is None
    else:
        assert body["improvement"]["accuracy_delta"].endswith("%")
        # Always explicitly signed, so a regression cannot be misread as a gain.
        assert body["improvement"]["accuracy_delta"][0] in {"+", "-"}


# ---------------------------------------------------------------------------
# POST /api/v1/auth/login  (PRD "good-to-have")
# ---------------------------------------------------------------------------
def test_login_with_correct_credentials_returns_token(client):
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "password123"}
    )
    assert response.status_code == 200

    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    # A JWT is three dot-separated base64url segments (header.payload.signature).
    assert body["access_token"].count(".") == 2


def test_login_with_wrong_password_returns_401(client):
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "wrong"}
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# BERT -- skipped while fine-tuning is still running
# ---------------------------------------------------------------------------
def test_predict_bert_when_loaded(client, bert_available):
    """Exercises the BERT path, or documents why it could not run.

    Written now so that when fine-tuning finishes this test passes with no
    code change -- it stops skipping on its own as soon as the weights exist.
    """
    if not bert_available:
        pytest.skip(
            "Fine-tuned BERT weights are not in backend/saved_models/bert/ yet "
            "(training takes ~1 hour on CPU). Re-run pytest once it finishes."
        )

    response = client.post(PREDICT_URL, json={"text": CLEARLY_NEGATIVE, "model": "bert"})
    assert response.status_code == 200

    body = response.json()
    assert body["model_used"] == "bert"
    assert body["label"] == "Negative"
    assert 0.5 <= body["confidence"] <= 1.0


def test_predict_bert_returns_503_when_not_loaded(client, bert_available):
    """The other side of the same coin: PRD section 8.3's "model not loaded yet".

    This is the test that proves the 503 path works while training runs, and it
    inverts cleanly afterwards -- exactly one of this test and the one above
    executes on any given run, so the BERT path is always covered.
    """
    if bert_available:
        pytest.skip("BERT is loaded, so the not-loaded path cannot be exercised.")

    response = client.post(PREDICT_URL, json={"text": CLEARLY_NEGATIVE, "model": "bert"})
    assert response.status_code == 503
    assert "not loaded" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Explainability -- stretch goals S1 (attention) and S2 (LIME)
# ---------------------------------------------------------------------------
ATTENTION_URL = "/api/v1/explain/attention"
LIME_URL = "/api/v1/explain/lime"


def test_explain_attention_returns_one_weight_per_token(client, bert_available):
    """Regression test for the SDPA bug (Challenges and Caveats/08): a model
    loaded without attn_implementation="eager" returns an EMPTY attentions
    tuple instead of raising, so this asserts real, non-empty, well-formed
    output rather than just a 200 status -- a 200 with an empty token list
    would have silently passed a weaker test.
    """
    if not bert_available:
        pytest.skip("BERT not loaded yet; see test_predict_bert_when_loaded.")

    response = client.post(ATTENTION_URL, json={"text": CLEARLY_NEGATIVE})
    assert response.status_code == 200

    body = response.json()
    assert body["label"] == "Negative"
    assert len(body["tokens"]) > 0
    assert body["tokens"][0]["token"] == "[CLS]"
    # Every weight is normalised into [CLS]-relative [0, 1].
    assert all(0.0 <= t["weight"] <= 1.0 for t in body["tokens"])
    # At least one non-special token must carry real signal -- an all-zero
    # response would mean the attention extraction silently broke again.
    assert max(t["weight"] for t in body["tokens"] if t["token"] not in ("[CLS]", "[SEP]")) > 0


def test_explain_attention_empty_text_returns_400(client, bert_available):
    if not bert_available:
        pytest.skip("BERT not loaded yet; see test_predict_bert_when_loaded.")
    response = client.post(ATTENTION_URL, json={"text": "   "})
    assert response.status_code == 400


@pytest.mark.parametrize(
    ("text", "expected_label"),
    [(CLEARLY_POSITIVE, "Positive"), (CLEARLY_NEGATIVE, "Negative")],
)
def test_explain_lime_tfidf_covers_both_labels(client, tfidf_available, text, expected_label):
    """Regression test for the LIME label-default bug (Challenges and
    Caveats/08): LimeTextExplainer only computes label (1,) ["Positive"] by
    default, so a Negative prediction used to raise KeyError(0) here. Running
    this for BOTH labels is what would have caught that the first time.
    """
    if not tfidf_available:
        pytest.skip("TF-IDF baseline not loaded.")

    response = client.post(LIME_URL, json={"text": text, "model": "tfidf", "num_features": 5})
    assert response.status_code == 200

    body = response.json()
    assert body["label"] == expected_label
    assert body["model_used"] == "tfidf"
    assert 1 <= len(body["top_features"]) <= 5
    # Sorted by |weight| descending -- the most decisive word comes first.
    weights = [abs(f["weight"]) for f in body["top_features"]]
    assert weights == sorted(weights, reverse=True)


def test_explain_lime_single_word_returns_400(client, tfidf_available):
    """LIME explains a prediction by perturbing words out one at a time --
    meaningless with nothing left to remove."""
    if not tfidf_available:
        pytest.skip("TF-IDF baseline not loaded.")
    response = client.post(LIME_URL, json={"text": "terrible", "model": "tfidf"})
    assert response.status_code == 400


def test_explain_lime_rejects_both_as_a_model_choice(client):
    """PRD-contract test, not model-dependent: LIME explains one model at a
    time, so model="both" must fail validation before any model is touched."""
    response = client.post(LIME_URL, json={"text": CLEARLY_NEGATIVE, "model": "both"})
    assert response.status_code == 422


def test_explain_lime_bert_when_loaded(client, bert_available):
    if not bert_available:
        pytest.skip("BERT not loaded yet; see test_predict_bert_when_loaded.")
    response = client.post(LIME_URL, json={"text": CLEARLY_NEGATIVE, "model": "bert"})
    assert response.status_code == 200
    assert response.json()["model_used"] == "bert"
