"""Standalone FastAPI app that serves BERT inference for the Support-Ticket
Sentiment Classifier, deployed as a free Hugging Face Space.

Why this exists: Render's free web service tier is 512MB RAM / 0.1 CPU, and
BERT-base's weights alone are ~440MB once loaded into memory -- not a safe
fit alongside the rest of the API. A Hugging Face Space's free CPU tier gives
2 vCPU / 16GB RAM, built for exactly this (hosting a model), so BERT
inference runs HERE instead, and the Render backend
(backend/models/bert_remote.py) calls this Space over HTTP for every BERT
request. TF-IDF, auth and rate limiting stay on Render -- only the heavy
model moved. See Challenges and Caveats/58 for the full reasoning.

Deliberately standalone: this file does not import anything from backend/.
A Space is a separate deployable unit with its own Docker build context, and
duplicating the ~60 lines of inference logic that actually matter is simpler
and more robust than threading one shared package across two different
hosts with different dependency sets.
"""

from __future__ import annotations

import logging
import os
import secrets
from contextlib import asynccontextmanager

import numpy as np
import torch
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field
from transformers import AutoModelForSequenceClassification, AutoTokenizer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s")
logger = logging.getLogger("hf_space.app")

# Must match backend/training/train_bert.py's MAX_LENGTH and
# backend/models/bert_classifier.py's copy of the same constant. A mismatch
# would not raise -- it would just truncate differently than at training
# time, degrading accuracy silently.
MAX_LENGTH = 64
LABEL_NAMES = ["Negative", "Positive"]

# Set once in this Space's Settings -> Variables and secrets, after running
# backend/training/push_to_hub.py locally.
BERT_HF_REPO_ID = os.environ.get("BERT_HF_REPO_ID", "")

# Shared secret the Render backend must send as `X-API-Key`. Not a real auth
# system -- it exists only so this Space's free compute (and the HF account
# quota behind it) cannot be hammered by a stranger who finds the URL. Left
# unset, the Space stays open, which is convenient while testing it directly
# but should never be true once BERT_SPACE_URL is wired into Render.
SPACE_API_KEY = os.environ.get("SPACE_API_KEY", "")

_state: dict[str, object] = {"tokenizer": None, "model": None, "device": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the model once at startup. Unlike backend/model_registry.py, a
    failure here is fatal and SHOULD crash the Space: this process exists
    for exactly one purpose, so there is no partial-service mode to fall
    back to the way the main API falls back to TF-IDF-only.
    """
    if not BERT_HF_REPO_ID:
        raise RuntimeError(
            "BERT_HF_REPO_ID is not set. Push the fine-tuned model once with "
            "`python -m backend.training.push_to_hub <repo-id>` from the main "
            "project, then set this Space's BERT_HF_REPO_ID secret to that "
            "repo id (Settings -> Variables and secrets)."
        )
    if not SPACE_API_KEY:
        logger.warning(
            "SPACE_API_KEY is not set -- this Space will accept requests from "
            "anyone who finds its URL. Set it before wiring BERT_SPACE_URL "
            "into the Render backend."
        )

    logger.info("Loading %s ...", BERT_HF_REPO_ID)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    tokenizer = AutoTokenizer.from_pretrained(BERT_HF_REPO_ID)
    # attn_implementation="eager": transformers' default SDPA kernel fuses
    # attention and never materialises per-head probability tensors, which
    # /explain_attention needs to read. See
    # backend/models/bert_classifier.py and Challenges and Caveats/08.
    model = AutoModelForSequenceClassification.from_pretrained(
        BERT_HF_REPO_ID, attn_implementation="eager"
    )
    model.to(device)
    model.eval()

    _state["tokenizer"] = tokenizer
    _state["model"] = model
    _state["device"] = device
    logger.info("Model ready on device=%s", device)

    yield

    logger.info("Shutting down.")


app = FastAPI(title="Support-Ticket BERT Inference Space", lifespan=lifespan)


def _require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not SPACE_API_KEY:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, SPACE_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key.",
        )


class TextsRequest(BaseModel):
    texts: list[str] = Field(..., min_length=1)


class TextRequest(BaseModel):
    text: str


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "model_loaded": _state["model"] is not None,
        "repo_id": BERT_HF_REPO_ID,
    }


@torch.no_grad()
def _predict_batch(texts: list[str]) -> list[dict]:
    tokenizer = _state["tokenizer"]
    model = _state["model"]
    device = _state["device"]
    encoded = tokenizer(
        texts, truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt"
    )
    encoded = {key: value.to(device) for key, value in encoded.items()}
    logits = model(**encoded).logits
    probabilities = torch.softmax(logits, dim=-1)
    confidences, label_ids = probabilities.max(dim=-1)
    return [
        {"label": LABEL_NAMES[int(lid)], "label_id": int(lid), "confidence": round(float(c), 4)}
        for lid, c in zip(label_ids.tolist(), confidences.tolist())
    ]


@torch.no_grad()
def _predict_proba(texts: list[str]) -> np.ndarray:
    tokenizer = _state["tokenizer"]
    model = _state["model"]
    device = _state["device"]
    encoded = tokenizer(
        texts, truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt"
    )
    encoded = {key: value.to(device) for key, value in encoded.items()}
    logits = model(**encoded).logits
    return torch.softmax(logits, dim=-1).cpu().numpy()


@torch.no_grad()
def _explain_attention(text: str) -> dict:
    tokenizer = _state["tokenizer"]
    model = _state["model"]
    device = _state["device"]
    encoded = tokenizer(text, truncation=True, max_length=MAX_LENGTH, return_tensors="pt")
    encoded = {key: value.to(device) for key, value in encoded.items()}
    output = model(**encoded, output_attentions=True)

    # Same derivation as backend/models/bert_classifier.py.explain_attention:
    # last layer, averaged over heads, [CLS]'s row (index 0) over every token.
    last_layer_attn = output.attentions[-1][0].mean(dim=0)
    cls_attention = last_layer_attn[0].cpu().numpy()

    token_ids = encoded["input_ids"][0].cpu().tolist()
    tokens = tokenizer.convert_ids_to_tokens(token_ids)

    # Exclude [CLS]'s attention to itself -- structurally large and would
    # otherwise flatten every other token's bar in the UI.
    display_weights = cls_attention.copy()
    if tokens and tokens[0] == tokenizer.cls_token:
        display_weights[0] = 0.0

    max_weight = float(display_weights.max()) if display_weights.size else 1.0
    normalised = (display_weights / max_weight) if max_weight > 0 else display_weights

    probabilities = torch.softmax(output.logits, dim=-1)[0]
    confidence, label_id = probabilities.max(dim=-1)

    return {
        "label": LABEL_NAMES[int(label_id)],
        "label_id": int(label_id),
        "confidence": round(float(confidence), 4),
        "tokens": [
            {"token": token, "weight": round(float(weight), 4)}
            for token, weight in zip(tokens, normalised)
        ],
    }


@app.post("/predict", dependencies=[Depends(_require_api_key)])
def predict(request: TextsRequest):
    for text in request.texts:
        if not text or not text.strip():
            raise HTTPException(status_code=400, detail="Input texts must not be empty.")
    return {"results": _predict_batch(request.texts)}


@app.post("/predict_proba", dependencies=[Depends(_require_api_key)])
def predict_proba(request: TextsRequest):
    for text in request.texts:
        if not text or not text.strip():
            raise HTTPException(status_code=400, detail="Input texts must not be empty.")
    return {"probabilities": _predict_proba(request.texts).tolist()}


@app.post("/explain_attention", dependencies=[Depends(_require_api_key)])
def explain_attention(request: TextRequest):
    if not request.text or not request.text.strip():
        raise HTTPException(status_code=400, detail="Input text must not be empty.")
    return _explain_attention(request.text)
