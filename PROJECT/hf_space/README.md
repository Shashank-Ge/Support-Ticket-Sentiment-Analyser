---
title: Support Ticket BERT Inference
emoji: 🤖
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Support-Ticket BERT Inference

A thin FastAPI service that loads the fine-tuned `bert-base-uncased`
sentiment classifier from the Hugging Face Hub and serves predictions over
HTTP. It exists solely so the Render-hosted backend of the
Support-Ticket Sentiment Classifier project does not have to run BERT
itself: Render's free tier is 512MB RAM, BERT's weights alone are ~440MB,
and this Space's free CPU tier (2 vCPU / 16GB RAM) is built for exactly
this. See `Challenges and Caveats/58` in the main project repo for the full
reasoning.

## Required secrets (Settings -> Variables and secrets)

| Name | Value |
|---|---|
| `BERT_HF_REPO_ID` | The model repo id produced by `backend/training/push_to_hub.py`, e.g. `yourname/support-ticket-bert-sst2` |
| `SPACE_API_KEY` | A random shared secret. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Also set as `BERT_SPACE_API_KEY` in Render -- without this, anyone who finds this Space's URL could spend its free compute quota. |

## Endpoints

- `GET /health` -- no auth required.
- `POST /predict` `{"texts": ["..."]}` -> `{"results": [{"label", "label_id", "confidence"}, ...]}`
- `POST /predict_proba` `{"texts": ["..."]}` -> `{"probabilities": [[p_negative, p_positive], ...]}`
- `POST /explain_attention` `{"text": "..."}` -> `{"label", "label_id", "confidence", "tokens": [{"token", "weight"}, ...]}`

The three POST routes require an `X-API-Key` header matching `SPACE_API_KEY`.

Not meant to be called directly by end users: it has no rate limiting and no
CORS policy, because its only expected caller is the Render backend
(`backend/models/bert_remote.py`), which already provides both.

## Deploying this Space

From `PROJECT/`, after `huggingface-cli login`:

```bash
python -m hf_space.deploy_space yourname/support-ticket-bert-space
```

See `deploy_space.py`'s docstring for the full prerequisite and follow-up steps.
