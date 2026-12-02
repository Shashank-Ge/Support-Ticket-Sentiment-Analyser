"""FastAPI application entry point for the Support-Ticket Sentiment Classifier.

Run from the PROJECT directory:
    .venv/Scripts/python.exe -m uvicorn backend.main:app --reload --port 8000

Then open http://127.0.0.1:8000/docs for the auto-generated Swagger UI.

Layout of the backend, so this file reads as a map of it:
    config.py           every environment variable, read once
    schemas.py          the complete HTTP contract as pydantic models
    model_registry.py   the load-once model instances (PRD section 7.3)
    rate_limit.py       sliding-window 429 middleware
    prediction_log.py   append-only JSONL log of served predictions
    models/             inference wrappers around the two trained artifacts
    training/           the scripts that produce those artifacts
    routers/            one module per endpoint group
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import (
    ALLOWED_ORIGINS,
    API_PREFIX,
    API_VERSION,
    JWT_SECRET_IS_DEFAULT,
)
from backend.model_registry import registry
from backend.rate_limit import RateLimitMiddleware
from backend.routers import auth, batch, explain, health, insights, metrics, predict

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
logger = logging.getLogger("backend.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load both models once, before the first request is served (PRD section 7.3).

    `lifespan` is the modern replacement for the deprecated `@app.on_event`
    decorators: code before `yield` runs at startup, code after runs at
    shutdown, and FastAPI guarantees startup completes before any request is
    handled -- so no request can ever race a half-loaded model.

    Crucially, `registry.load_all()` does not raise if a model is missing. BERT
    fine-tuning takes about an hour on CPU, so the app must come up and serve
    TF-IDF, /health and /metrics while `saved_models/bert/` is still empty.
    """
    logger.info("Starting Support-Ticket Sentiment Classifier API v%s", API_VERSION)
    registry.load_all()

    loaded = registry.available()
    if loaded:
        logger.info("Models ready: %s", ", ".join(loaded))
    else:
        # Not fatal: /health and /docs still work, and /predict correctly
        # returns 503. But it almost always means the training scripts were
        # never run, so say so loudly.
        logger.error(
            "No models loaded. /predict and /batch will return HTTP 503. "
            "Train them with: python -m backend.training.train_tfidf"
        )
    for name, reason in registry.load_errors.items():
        logger.warning("Model '%s' unavailable: %s", name, reason)

    if JWT_SECRET_IS_DEFAULT:
        logger.warning(
            "JWT_SECRET_KEY is not set; using the insecure development default. "
            "Set it in backend/.env before any real deployment (see .env.example)."
        )

    yield

    # Nothing to release: the models are plain in-memory objects with no
    # sockets or file handles held open, so letting the process exit is
    # sufficient. Said explicitly so the absence of teardown reads as a
    # decision rather than an omission.
    logger.info("Shutting down.")


app = FastAPI(
    title="Support-Ticket Sentiment Classifier API",
    description=(
        "Classifies text as **Positive** or **Negative** sentiment, comparing a "
        "fine-tuned `bert-base-uncased` model against a TF-IDF + Logistic "
        "Regression baseline.\n\n"
        "Both models are trained on the GLUE SST-2 dataset and evaluated on its "
        "872-row validation split. See `GET /api/v1/metrics` for the comparison."
    ),
    version=API_VERSION,
    lifespan=lifespan,
    # Swagger UI at /docs and ReDoc at /redoc are FastAPI defaults; named here
    # so it is obvious they are intentional parts of the deliverable (PRD G1).
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# Middleware. Order matters: middleware added LAST runs FIRST (it wraps the
# others), so the rate limiter added here sits inside CORS -- meaning a 429
# response still carries CORS headers and the browser can actually read it,
# rather than surfacing as an opaque network error in the React app.
# ---------------------------------------------------------------------------
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Return pydantic validation failures in this API's uniform `{"detail": ...}` shape.

    Two reasons to override FastAPI's default here:

    1. The default body is a nested list of error objects, so a client must
       parse a different shape for 422 than for every other error. Flattening
       it to one `detail` string means one parser for all failures.
    2. The PRD's error table (section 8.3) distinguishes 400 "empty or invalid
       input text" from 422 "request validation failure". An empty `text` is
       caught by our pydantic validator, which would naturally produce a 422 --
       so this handler inspects the errors and returns **400** when the only
       problem is blank text, matching the documented contract.
    """
    messages = []
    blank_text_only = True
    for error in exc.errors():
        # loc looks like ("body", "text") or ("body", "texts", 3).
        location = ".".join(str(part) for part in error["loc"][1:]) or "body"
        message = error.get("msg", "invalid value")
        messages.append(f"{location}: {message}")
        if "must not be empty" not in message:
            blank_text_only = False

    detail = "; ".join(messages)
    if blank_text_only and messages:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": f"Invalid input text. {detail}"},
        )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": detail},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Convert any unanticipated exception into a clean 500 (PRD section 8.3).

    The full traceback goes to the server log; the client gets a short message
    with no internals, since stack traces in HTTP responses leak file paths and
    library versions.
    """
    logger.exception("Unhandled error while serving %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error."},
    )


# ---------------------------------------------------------------------------
# Routes, all under /api/v1 so the version can change without breaking clients.
# ---------------------------------------------------------------------------
app.include_router(health.router, prefix=API_PREFIX)
app.include_router(predict.router, prefix=API_PREFIX)
app.include_router(batch.router, prefix=API_PREFIX)
app.include_router(metrics.router, prefix=API_PREFIX)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(explain.router, prefix=API_PREFIX)
app.include_router(insights.router, prefix=API_PREFIX)


@app.get("/", tags=["system"], summary="API index")
def root():
    """Point a human (or a curious evaluator) at the interactive docs."""
    return {
        "name": "Support-Ticket Sentiment Classifier API",
        "version": API_VERSION,
        "docs": "/docs",
        "endpoints": [
            f"{API_PREFIX}/health",
            f"{API_PREFIX}/predict",
            f"{API_PREFIX}/batch",
            f"{API_PREFIX}/insights",
            f"{API_PREFIX}/metrics",
            f"{API_PREFIX}/auth/login",
        ],
        "models_loaded": registry.available(),
    }
