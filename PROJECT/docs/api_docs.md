# API Documentation

**The authoritative, always-current reference is the live Swagger UI**, auto-generated
by FastAPI from the actual request/response models — never out of sync with the real
code, unlike a hand-written doc:

```
uvicorn backend.main:app --port 8000
```
then open **http://localhost:8000/docs** (Swagger) or **http://localhost:8000/redoc** (ReDoc).

This file is a quick-reference summary for reading without running the server.

## Base URL

`http://localhost:8000/api/v1` (dev). Port 8000 must be free — see the note in the
[project README](../README.md#port-8000-must-be-free).

## Endpoints

### `POST /predict`
Single-text sentiment prediction.
```json
// Request
{ "text": "Your app keeps crashing and I've lost my data twice!", "model": "bert" }
// model: "bert" | "tfidf" | "both" (default: "bert")

// Response (model = "bert" or "tfidf")
{ "text": "...", "label": "Negative", "label_id": 0, "confidence": 0.976,
  "model_used": "bert", "processing_time_ms": 142 }

// Response (model = "both")
{ "text": "...",
  "predictions": {
    "bert":  { "label": "Negative", "label_id": 0, "confidence": 0.98, "processing_time_ms": 142 },
    "tfidf": { "label": "Negative", "label_id": 0, "confidence": 0.76, "processing_time_ms": 2 }
  },
  "agreement": true, "unavailable": [], "model_used": "both", "processing_time_ms": 144 }
```

### `POST /batch`
Up to 100 texts at once.
```json
// Request
{ "texts": ["...", "...", "..."], "model": "bert" }

// Response
{ "results": [ { "text": "...", "label": "Positive", "confidence": 0.93 }, ... ],
  "summary": { "total": 3, "positive_count": 2, "negative_count": 1,
               "positive_percentage": 66.7, "negative_percentage": 33.3 },
  "model_used": "bert", "total_processing_time_ms": 387 }
```

### `POST /insights`
Summarizes an already-classified batch (the `results` array from `/batch`, or
an extension scan) into root-cause themes, a 2x2 priority grid, and
appreciation points. No re-inference happens here -- pure CPU text
clustering (`backend/insights.py`), always free, always correct. Accepts up
to `MAX_INSIGHTS_SIZE` (default 20,000) rows -- sized for a real company's
review volume, not one inference call. The offline clustering's
critical/urgent guess comes from a keyword list tuned for SaaS support
tickets, so it's a weak guess outside that domain (e.g. movie reviews). If
`GROQ_API_KEY` is configured (see `backend/.env.example`), an LLM reads
each cluster's real example quotes and can re-label AND re-prioritize it
based on what's actually being reviewed, not just reword the SaaS-flavored
guess; `ai_polished` says whether that happened. Either way the
counts/percentages/quotes are the real, grounded data -- the LLM only
ever rephrases/re-judges what it was given, never invents a new fact.
```json
// Request
{ "results": [ { "text": "App crashed at checkout", "label": "Negative", "label_id": 0, "confidence": 0.95 }, ... ] }

// Response
{ "negative_themes": [ { "id": 0, "label": "checkout crash", "count": 12,
      "pct_of_label": 0.24, "pct_of_total": 0.18, "avg_confidence": 0.93,
      "examples": ["App crashed at checkout", "..."],
      "critical": true, "urgent": true, "quadrant": "critical_urgent",
      "summary": "...", "action": "..." }, ... ],
  "critical_urgent": [ /* same shape, filtered */ ],
  "critical_not_urgent": [ /* ... */ ],
  "urgent_minor": [ /* ... */ ],
  "low_priority": [ /* ... */ ],
  "appreciation_points": [ /* same shape; critical/urgent/quadrant/action are null */ ],
  "negative_total": 50, "positive_total": 50, "ai_polished": true }
```

### `GET /metrics`
BERT vs TF-IDF evaluation comparison, read live from `metrics_report.json`.
```json
{ "bert": { "accuracy": 0.9163, "f1_score": 0.9181, "precision": 0.915, "recall": 0.9212,
            "evaluation_set": "GLUE SST-2 dev split (872 examples)" },
  "tfidf_baseline": { "accuracy": 0.8165, "f1_score": 0.8257, "precision": 0.7996, "recall": 0.8536,
                       "evaluation_set": "GLUE SST-2 dev split (872 examples)" },
  "improvement": { "accuracy_delta": "+9.98%", "f1_delta": "+9.24%" } }
```

### `GET /health`
```json
{ "status": "healthy", "bert_model_loaded": true, "tfidf_model_loaded": true, "version": "1.0.0" }
```

### `POST /auth/login`
Demo JWT auth. `{ "username": "admin", "password": "password123" }` → `{ "access_token": "...", "token_type": "bearer" }`.

### `POST /explain/attention`
Stretch goal S1. BERT-only (TF-IDF has no attention mechanism) — which input
tokens BERT's final layer attended to when forming its decision.
```json
// Request
{ "text": "This product is terrible" }

// Response
{ "text": "...", "label": "Negative", "label_id": 0, "confidence": 0.97,
  "tokens": [ { "token": "[CLS]", "weight": 0.0 }, { "token": "this", "weight": 0.18 },
              { "token": "terrible", "weight": 1.0 }, { "token": "[SEP]", "weight": 0.05 } ] }
```
`weight` is normalised so the max token is 1.0. A heuristic, not proof of causal
importance — see `backend/explain.py`'s module docstring.

### `POST /explain/lime`
Stretch goal S2. Works for either model — perturbs the input and fits a local
interpretable model to see how the prediction actually moves.
```json
// Request
{ "text": "This product is terrible", "model": "bert", "num_features": 6 }

// Response
{ "text": "...", "label": "Negative", "label_id": 0, "confidence": 0.97, "model_used": "bert",
  "top_features": [ { "word": "terrible", "weight": 0.42 }, { "word": "product", "weight": -0.03 } ] }
```
`weight > 0` pushed the prediction toward the predicted label; `weight < 0` pushed
away from it. Noticeably slower than `/predict` — it reruns inference ~200 times
per explanation (`num_samples` in `backend/explain.py`).

## Error codes

| Code | Scenario |
|---|---|
| 200 | Success |
| 400 | Empty or invalid input text |
| 422 | Request validation failure (bad `model` value, >100 texts in `/batch`) |
| 429 | Rate limit exceeded (>100 requests/minute) |
| 500 | Model inference failure |
| 503 | Model not loaded yet (BERT while training, or if training was never run) |

Full schema details, including every field's type and constraints, are in the live
`/docs` page — generated directly from `backend/schemas.py`'s pydantic models, so it
can never drift from what the code actually accepts and returns.
