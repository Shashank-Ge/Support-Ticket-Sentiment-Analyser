"""Pydantic request/response models -- the API's contract, in one file.

Keeping every schema here (rather than next to its router) means the whole
HTTP contract can be read top-to-bottom in one place, and means FastAPI's
auto-generated Swagger page at /docs is populated from a single source.

Field descriptions and `json_schema_extra` examples are not decoration: they
are what /docs renders, which is how the frontend author discovers this API
without reading the Python.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator

from backend.config import MAX_BATCH_SIZE, MAX_INSIGHTS_SIZE, MAX_TEXT_LENGTH


class ModelChoice(str, Enum):
    """Which model should answer a prediction request.

    A str-Enum rather than a plain string so that an unknown value is rejected
    by pydantic with an automatic HTTP 422 listing the valid options, instead
    of reaching a router that has to hand-roll the same check.
    """

    BERT = "bert"
    TFIDF = "tfidf"
    BOTH = "both"


def _validate_text(value: str) -> str:
    """Shared text validation: non-blank, and not absurdly long.

    `min_length=1` on the field alone would accept "   ", which the models
    cannot classify meaningfully, so the blank check happens here.
    """
    if not value or not value.strip():
        raise ValueError("Text must not be empty or whitespace only.")
    if len(value) > MAX_TEXT_LENGTH:
        raise ValueError(f"Text must be at most {MAX_TEXT_LENGTH} characters.")
    return value


# ---------------------------------------------------------------------------
# POST /api/v1/predict
# ---------------------------------------------------------------------------
class PredictRequest(BaseModel):
    text: str = Field(..., description="The text to classify.")
    model: ModelChoice = Field(
        default=ModelChoice.BERT,
        description=(
            "Which classifier to use. 'bert' (fine-tuned), 'tfidf' (baseline) "
            "or 'both' to compare them side by side. Defaults to 'bert'."
        ),
    )

    # Defaulting `model` rather than requiring it is a deliberate choice: the
    # PRD's own example request always sends it, but a client that omits it
    # clearly wants the project's headline model, and a 422 there would be
    # pedantry. An *invalid* value is still a 422.
    @field_validator("text")
    @classmethod
    def text_must_be_meaningful(cls, value: str) -> str:
        return _validate_text(value)

    model_config = {
        "json_schema_extra": {
            "example": {"text": "This product is terrible", "model": "bert"}
        }
    }


class PredictResponse(BaseModel):
    """Response for `model` = "bert" or "tfidf" (PRD section 8.2)."""

    text: str = Field(..., description="The text that was classified, echoed back.")
    label: str = Field(..., description='"Positive" or "Negative".')
    label_id: int = Field(..., description="0 for Negative, 1 for Positive.")
    confidence: float = Field(
        ..., description="Probability assigned to the returned label, 0.0-1.0."
    )
    model_used: str = Field(..., description='"bert" or "tfidf".')
    processing_time_ms: int = Field(
        ..., description="Server-side inference time in milliseconds."
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "text": "This product is terrible",
                "label": "Negative",
                "label_id": 0,
                "confidence": 0.976,
                "model_used": "bert",
                "processing_time_ms": 142,
            }
        }
    }


class ModelPrediction(BaseModel):
    """One model's verdict, used inside the "both" comparison response."""

    label: str
    label_id: int
    confidence: float
    processing_time_ms: int


class ComparisonResponse(BaseModel):
    """Response for `model` = "both".

    The PRD gives no example for "both", so this shape was designed to make the
    frontend's comparison view trivial: one entry per model under its own key,
    plus a precomputed `agreement` flag so the UI does not have to compare
    labels itself (and cannot get that comparison subtly wrong).
    """

    text: str
    predictions: dict[str, ModelPrediction] = Field(
        ...,
        description=(
            'Keyed by model name, e.g. {"bert": {...}, "tfidf": {...}}. A model '
            "that is not loaded is omitted and named in `unavailable` instead."
        ),
    )
    agreement: bool | None = Field(
        None,
        description=(
            "True if every available model returned the same label. None when "
            "fewer than two models were available to compare."
        ),
    )
    unavailable: list[str] = Field(
        default_factory=list,
        description="Models that could not answer (e.g. BERT still training).",
    )
    model_used: str = Field("both", description="Always 'both' for this shape.")
    processing_time_ms: int = Field(
        ..., description="Total wall-clock time for all models."
    )


# ---------------------------------------------------------------------------
# POST /api/v1/batch
# ---------------------------------------------------------------------------
class BatchRequest(BaseModel):
    texts: list[str] = Field(
        ...,
        min_length=1,
        max_length=MAX_BATCH_SIZE,
        description=f"1-{MAX_BATCH_SIZE} texts to classify.",
    )
    model: ModelChoice = Field(
        default=ModelChoice.BERT,
        description="Which classifier to use. 'both' is not supported for batch.",
    )

    # `max_length` above is what produces the PRD-mandated rejection for >100
    # texts: pydantic raises, FastAPI returns 422. (The PRD's error table lists
    # "400/422" for this case; 422 is the one FastAPI emits for body-validation
    # failures, and it carries a precise machine-readable reason, so we let it.)
    @field_validator("texts")
    @classmethod
    def texts_must_be_meaningful(cls, value: list[str]) -> list[str]:
        for index, text in enumerate(value):
            try:
                _validate_text(text)
            except ValueError as exc:
                raise ValueError(f"texts[{index}]: {exc}") from exc
        return value

    @field_validator("model")
    @classmethod
    def reject_both(cls, value: ModelChoice) -> ModelChoice:
        if value is ModelChoice.BOTH:
            raise ValueError(
                "model='both' is not supported for batch requests; call /batch "
                "once per model so the per-model summary stays unambiguous."
            )
        return value

    model_config = {
        "json_schema_extra": {
            "example": {
                "texts": ["Great service!", "Awful experience", "It was fine"],
                "model": "bert",
            }
        }
    }


class BatchResultItem(BaseModel):
    text: str
    label: str
    label_id: int
    confidence: float


class BatchSummary(BaseModel):
    """Aggregate counts, precomputed server-side for the dashboard's pie chart."""

    total: int
    positive_count: int
    negative_count: int
    positive_percentage: float
    negative_percentage: float


class BatchResponse(BaseModel):
    results: list[BatchResultItem]
    summary: BatchSummary
    model_used: str
    total_processing_time_ms: int


# ---------------------------------------------------------------------------
# POST /api/v1/insights
# ---------------------------------------------------------------------------
class InsightsRequest(BaseModel):
    """Takes already-classified results (from /batch or an extension scan) --
    no re-inference happens here, this endpoint only summarises a batch the
    caller already classified. Sized for a company's real review volume
    (thousands of rows), not for a single inference call -- see
    MAX_INSIGHTS_SIZE in backend/config.py.
    """

    results: list[BatchResultItem] = Field(
        ...,
        min_length=1,
        max_length=MAX_INSIGHTS_SIZE,
        description=(
            f"1-{MAX_INSIGHTS_SIZE} already-classified items, e.g. the `results` array from a /batch response."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "results": [
                    {"text": "Great service!", "label": "Positive", "label_id": 1, "confidence": 0.97},
                    {"text": "App crashed during checkout", "label": "Negative", "label_id": 0, "confidence": 0.95},
                ]
            }
        }
    }


class ThemeOut(BaseModel):
    id: int
    label: str = Field(..., description="The keyword/phrase that defines this theme.")
    count: int
    pct_of_label: float = Field(..., description="Share (0.0-1.0) of that label's (negative/positive) total.")
    pct_of_total: float = Field(..., description="Share (0.0-1.0) of ALL classified items, both labels combined.")
    avg_confidence: float
    examples: list[str] = Field(..., description="1-3 representative ticket quotes, truncated.")
    critical: bool = Field(False, description="High business impact (fraud, data loss, security, or a widespread pattern). Negative themes only.")
    urgent: bool = Field(False, description="Time-sensitive, can't wait (active outage, no response). Negative themes only.")
    quadrant: str | None = Field(
        None,
        description=(
            '"critical_urgent" | "critical_not_urgent" | "urgent_minor" | "low_priority" for negative '
            "themes; null for appreciation themes."
        ),
    )
    summary: str = Field(..., description="One-sentence root-cause (or appreciation) description.")
    action: str | None = Field(
        None, description="Suggested fix for the support team; null for appreciation themes."
    )


class InsightsResponse(BaseModel):
    negative_themes: list[ThemeOut] = Field(..., description="Every extracted negative issue, unfiltered.")
    critical_urgent: list[ThemeOut] = Field(..., description="Needs attention right now.")
    critical_not_urgent: list[ThemeOut] = Field(..., description="Real business impact, can be scheduled.")
    urgent_minor: list[ThemeOut] = Field(..., description="Someone's actively blocked, but low severity.")
    low_priority: list[ThemeOut] = Field(..., description="Worth knowing, not worth acting on today.")
    appreciation_points: list[ThemeOut] = Field(..., description="Themes drawn from positive tickets.")
    negative_total: int
    positive_total: int
    ai_polished: bool = Field(
        ..., description="True if an LLM rewrote the theme text; false if GROQ_API_KEY was unset or the call failed."
    )


# ---------------------------------------------------------------------------
# GET /api/v1/metrics
# ---------------------------------------------------------------------------
class ModelMetrics(BaseModel):
    accuracy: float
    f1_score: float
    precision: float
    recall: float
    evaluation_set: str


class ImprovementMetrics(BaseModel):
    """BERT minus baseline, preformatted for display.

    Strings rather than floats, because the PRD's example response shows
    "+8.03%" -- a signed, two-decimal, percentage-point delta. Formatting it
    once here means the React app, the markdown report and Swagger all show
    the identical string instead of three slightly different roundings.
    """

    accuracy_delta: str
    f1_delta: str


class MetricsResponse(BaseModel):
    bert: ModelMetrics | None = Field(
        None, description="Null while BERT fine-tuning has not finished."
    )
    tfidf_baseline: ModelMetrics | None = Field(
        None, description="Null if the baseline has not been trained."
    )
    improvement: ImprovementMetrics | None = Field(
        None, description="Null unless BOTH models' metrics are available."
    )


# ---------------------------------------------------------------------------
# GET /api/v1/health
# ---------------------------------------------------------------------------
class HealthResponse(BaseModel):
    status: str = Field(..., description='"healthy" whenever the process is serving.')
    bert_model_loaded: bool
    tfidf_model_loaded: bool
    version: str


# ---------------------------------------------------------------------------
# POST /api/v1/auth/login
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str
    password: str

    model_config = {
        "json_schema_extra": {
            "example": {"username": "admin", "password": "password123"}
        }
    }


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Token lifetime in seconds.")


# ---------------------------------------------------------------------------
# Explainability (PRD stretch goal S1: attention visualization, S2: LIME)
# ---------------------------------------------------------------------------
class AttentionExplainRequest(BaseModel):
    text: str = Field(..., description="The text to explain. BERT only.")

    @field_validator("text")
    @classmethod
    def text_must_be_meaningful(cls, value: str) -> str:
        return _validate_text(value)

    model_config = {
        "json_schema_extra": {"example": {"text": "This product is terrible"}}
    }


class AttentionToken(BaseModel):
    token: str = Field(..., description="One BERT WordPiece token, including [CLS]/[SEP].")
    weight: float = Field(
        ..., ge=0.0, le=1.0,
        description="Last-layer [CLS] attention to this token, normalised so the max is 1.0.",
    )


class AttentionExplainResponse(BaseModel):
    text: str
    label: str
    label_id: int
    confidence: float
    tokens: list[AttentionToken] = Field(
        ..., description="One entry per WordPiece token, in sentence order."
    )


class LimeExplainRequest(BaseModel):
    text: str = Field(..., description="The text to explain. Needs at least two words.")
    model: ModelChoice = Field(
        default=ModelChoice.BERT,
        description="Which classifier to explain. 'both' is not supported here.",
    )
    num_features: int = Field(
        default=6, ge=1, le=15,
        description="How many top contributing words to return.",
    )

    @field_validator("text")
    @classmethod
    def text_must_be_meaningful(cls, value: str) -> str:
        return _validate_text(value)

    @field_validator("model")
    @classmethod
    def model_must_not_be_both(cls, value: ModelChoice) -> ModelChoice:
        if value is ModelChoice.BOTH:
            raise ValueError("LIME explains one model at a time; use 'bert' or 'tfidf'.")
        return value

    model_config = {
        "json_schema_extra": {
            "example": {"text": "This product is terrible", "model": "bert", "num_features": 6}
        }
    }


class LimeFeature(BaseModel):
    word: str
    weight: float = Field(
        ..., description="Positive = pushed toward the predicted label; negative = away from it."
    )


class LimeExplainResponse(BaseModel):
    text: str
    label: str
    label_id: int
    confidence: float
    model_used: str
    top_features: list[LimeFeature] = Field(..., description="Sorted by |weight| descending.")


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class ErrorResponse(BaseModel):
    """Uniform error body, so clients parse one shape for every failure.

    Registered as the documented response model for 400/429/500/503 in the
    routers, which is what makes /docs show clients what a failure looks like.
    """

    detail: str = Field(..., description="Human-readable explanation.")
