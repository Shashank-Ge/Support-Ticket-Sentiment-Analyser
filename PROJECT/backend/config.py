"""Application settings, read once from the environment at import time.

Everything configurable lives here so that no other module calls `os.getenv`.
That keeps the list of environment variables discoverable (it is exactly the
set of names in this file, which is what `.env.example` documents) instead of
scattered across routers.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# PROJECT/backend/
BACKEND_DIR = Path(__file__).resolve().parent
SAVED_MODELS_DIR = BACKEND_DIR / "saved_models"

METRICS_REPORT_PATH = SAVED_MODELS_DIR / "metrics_report.json"
PREDICTION_LOG_PATH = SAVED_MODELS_DIR / "prediction_logs.jsonl"

# Loads backend/.env if present. `override=False` means a real environment
# variable always beats the file, which is what you want in Docker where
# config arrives via `-e` flags rather than a mounted file.
load_dotenv(BACKEND_DIR / ".env", override=False)

API_VERSION = "1.0.0"
API_PREFIX = "/api/v1"

# ---------------------------------------------------------------------------
# CORS -- the React dev server's origins (PRD section 7.3)
# ---------------------------------------------------------------------------
# Both spellings of localhost are listed because browsers treat them as
# distinct origins: a page served from 127.0.0.1:3000 would be blocked by a
# policy that only allows localhost:3000.
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]

# ---------------------------------------------------------------------------
# Request limits (PRD section 7.3)
# ---------------------------------------------------------------------------
MAX_BATCH_SIZE = int(os.getenv("MAX_BATCH_SIZE", "100"))
MAX_TEXT_LENGTH = int(os.getenv("MAX_TEXT_LENGTH", "5000"))

# Separate, much larger cap for POST /api/v1/insights. MAX_BATCH_SIZE above
# governs a single /predict or /batch call (one BERT forward pass), which
# stays small so that call stays fast -- the frontend/extension already
# chunk a big CSV into many /batch calls of <=MAX_BATCH_SIZE each. /insights
# is different: it runs once over the WHOLE classified set at the end (pure
# CPU text clustering, no model inference), so it is sized for "a company's
# actual review volume" rather than "one inference request". backend/
# insights.py switches its clustering algorithm automatically above
# SIMILARITY_CLUSTER_MAX_DOCS so this stays safe on a free-tier host even
# at the top of this range.
MAX_INSIGHTS_SIZE = int(os.getenv("MAX_INSIGHTS_SIZE", "20000"))

# Rate limit: 100 requests per 60 seconds per client IP -> HTTP 429.
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

# ---------------------------------------------------------------------------
# Demo authentication (PRD "good-to-have" G-series)
# ---------------------------------------------------------------------------
# A single hardcoded demo user is a deliberate scope decision: the PRD asks for
# a working login demo, not user management, so there is no database, no
# registration and no password hashing table. The credentials below are the
# PRD's own example values and are NOT secret -- they are presentation
# credentials for a college project, which is why they can sit in source.
DEMO_USERNAME = os.getenv("DEMO_USERNAME", "admin")
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "password123")

# The signing key DOES matter, hence the env var. The fallback exists only so
# that `uvicorn backend.main:app` works on a fresh clone with no .env; main.py
# logs a warning when the fallback is in use so it cannot slip into a real
# deployment unnoticed.
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
JWT_SECRET_IS_DEFAULT = not JWT_SECRET_KEY
if JWT_SECRET_IS_DEFAULT:
    JWT_SECRET_KEY = "insecure-development-only-key-change-me"

JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

# ---------------------------------------------------------------------------
# BERT weight source (cloud deployment)
# ---------------------------------------------------------------------------
# The fine-tuned weights are ~418MB, over GitHub's 100MB per-file limit, so
# they cannot ride along in the repo a host like Render builds from. Setting
# this to a Hugging Face Hub model repo id (e.g. "yourname/sentiment-bert-sst2")
# makes BERTClassifier download from the Hub instead of expecting a local
# saved_models/bert/ directory -- see backend/training/push_to_hub.py for the
# upload side, and Caveat 56 for the full reasoning. Local development is
# unaffected: an existing local directory is always preferred when present.
#
# In the deployed system this variable is read by the Hugging Face Space
# (hf_space/app.py), not by Render -- see BERT_SPACE_URL below. It still
# matters here too, for anyone running the full backend (with torch
# installed) somewhere other than Render without the Space in front of it.
BERT_HF_REPO_ID = os.getenv("BERT_HF_REPO_ID", "")

# ---------------------------------------------------------------------------
# BERT remote inference (Hugging Face Space) -- the actual Render deploy path
# ---------------------------------------------------------------------------
# When set, BERT inference is proxied over HTTP to a Hugging Face Space
# instead of being loaded in this process (see backend/models/bert_remote.py
# and hf_space/app.py). This exists because Render's free tier is 512MB RAM,
# which cannot safely hold BERT's ~440MB of weights alongside the rest of
# the API -- see Challenges and Caveats/58. Leave unset for local
# development; BERTClassifier (above) loads the model directly there.
BERT_SPACE_URL = os.getenv("BERT_SPACE_URL", "").rstrip("/")

# Shared secret sent as the `X-API-Key` header on every call to the Space.
# Must match that Space's own SPACE_API_KEY setting.
BERT_SPACE_API_KEY = os.getenv("BERT_SPACE_API_KEY", "")

# Generous on purpose: Hugging Face Spaces' free tier sleeps after
# inactivity (like Render's own free tier) and can take 20-60s to wake on
# the next request. A short timeout would turn a slow-but-working cold start
# into a spurious failure.
BERT_SPACE_TIMEOUT_SECONDS = float(os.getenv("BERT_SPACE_TIMEOUT_SECONDS", "60"))

# ---------------------------------------------------------------------------
# BERT in-process via quantized ONNX (the actual Render deploy path, as of
# Caveat 62) -- superseded the Hugging Face Space proxy above once HF made
# free CPU Spaces PRO-only. When set, model_registry loads
# backend/models/bert_onnx_classifier.py instead of either the full PyTorch
# BERTClassifier or the remote Space proxy: onnxruntime + tokenizers (no
# torch, no transformers) serving a dynamically-INT8-quantized export
# (~105MB vs ~418MB fp32), which is what actually fits Render's free 512MB
# RAM. Takes priority over BERT_SPACE_URL being unset, but BERT_SPACE_URL
# (if someone has a paid Space) still wins if both happen to be set -- see
# model_registry.py's load order.
BERT_ONNX_REPO_ID = os.getenv("BERT_ONNX_REPO_ID", "")

# ---------------------------------------------------------------------------
# Insights report AI polish (optional) -- see backend/insights.py and
# backend/llm_polish.py
# ---------------------------------------------------------------------------
# POST /api/v1/insights always returns real, correct theme data computed
# offline (TF-IDF theme clustering, zero cost, zero network). This section
# is purely optional: when GROQ_API_KEY is set, that data is additionally
# sent to an LLM to be rewritten as polished prose. Leave unset and the
# endpoint still works correctly -- it just returns the deterministic text
# and reports `ai_polished: false` so the frontend can show an "Offline
# themes" badge instead of "AI-enhanced".
#
# Defaults point at Groq's free tier (no credit card required, OpenAI-
# compatible chat-completions API). Gemini's and OpenRouter's OpenAI-compat
# endpoints both also work here -- just point GROQ_BASE_URL/GROQ_MODEL at
# them and set GROQ_API_KEY to that provider's key. The variable names stay
# "GROQ_*" because that is the default provider, not because the code is
# tied to it.
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
