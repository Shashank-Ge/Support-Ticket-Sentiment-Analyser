<div align="center">

# Support-Ticket Sentiment Classifier

### Fine-tuned BERT vs. a TF-IDF baseline, serving live sentiment predictions through a FastAPI backend and a React analytics dashboard.

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black)](https://reactjs.org)
[![Transformers](https://img.shields.io/badge/%F0%9F%A4%97%20Transformers-5.x-FFD21E?style=flat-square)](https://huggingface.co)

**Track:** Advanced Data Science &nbsp;·&nbsp; **Dataset:** [SST-2](https://huggingface.co/datasets/nyu-mll/glue) (GLUE Benchmark)

</div>

---

## What this is

Customer support teams drown in ticket volume long before they can triage it by
hand. This project automates the first pass: given a ticket or review's text, it
predicts whether the sentiment is **Positive** or **Negative**, using two models
built from scratch for this project and compared head-to-head:

| | Model | Approach |
|---|---|---|
| **Primary** | `bert-base-uncased`, fine-tuned | Transformer, pretrained on general English, fine-tuned here on SST-2 |
| **Baseline** | TF-IDF + Logistic Regression | Classical bag-of-words NLP, the thing BERT has to beat |

Both are served behind one REST API; a React dashboard lets you analyze single
tickets, bulk-upload a CSV of tickets, watch sentiment trends, and read the formal
evaluation comparing the two models.

Beyond the raw positive/negative split, bulk analysis (and the Chrome extension's
page scan) also run an **actionable insights** pass: negative tickets are clustered
into root-cause issues and triaged into a 2x2 priority grid (critical & urgent /
critical, not urgent / urgent, minor / low priority), each with a real percentage
share and a suggested fix, while positive tickets are summarized into appreciation
points — what's actually working. The clustering itself (TF-IDF + similarity, or
MiniBatchKMeans at larger scale) is free, runs offline, and uses a keyword list
tuned for SaaS support tickets to guess critical/urgent — which is a poor guess
for, say, movie reviews. An optional free-tier Groq key (`GROQ_API_KEY`, see
`backend/.env.example`) hands the LLM each cluster's real quotes and lets it
re-label AND re-prioritize based on what's actually being reviewed (software,
a film, a product, anything), rather than just rewording the SaaS-flavored
guess — still grounded only in the facts it was given, never inventing one.

Grounding paper: Devlin et al., *BERT: Pre-training of Deep Bidirectional
Transformers for Language Understanding*, NAACL 2019.

## Architecture

![architecture diagram](docs/architecture_diagram.svg)

```
support-ticket-sentiment-analyser/PROJECT/
├── backend/                  FastAPI + model training (Python)
│   ├── main.py                App entry point, CORS, startup model loading
│   ├── routers/                predict.py · batch.py · metrics.py · explain.py (+ health, auth)
│   ├── models/                 bert_classifier.py (local PyTorch) · bert_onnx_classifier.py
│   │                            (quantized ONNX, the Render deploy path) · bert_remote.py
│   │                            (legacy HF Space proxy) · tfidf_baseline.py
│   ├── training/               train_bert.py · train_tfidf.py · evaluate.py ·
│   │                            export_onnx.py · push_onnx_to_hub.py
│   ├── data/                   data_loader.py  -- single source of truth for SST-2 access
│   ├── labels.py               LABEL_NAMES / label_to_name, dependency-free (serving path)
│   ├── saved_models/           bert/ (gitignored, ~440MB) · bert_onnx/ (gitignored, ~105MB) ·
│   │                            tfidf_pipeline.pkl · metrics_report.json
│   └── tests/                  pytest suite
├── frontend/                 React 18 + Vite + Tailwind + framer-motion (JavaScript)
│   └── src/                    pages/ · components/ · services/api.js
├── hf_space/                 Legacy: standalone FastAPI app for a paid Hugging Face
│                              Space, superseded by the in-process ONNX path (see Deployment)
├── notebooks/                 Exploration notebooks (real, executed outputs)
├── docs/                      architecture diagram, evaluation report
├── start.sh                   one command: launches backend + frontend together
└── docker-compose.yml
```

## Quick start

### One command for everything

Once dependencies are installed once (venv + `pip install`, `npm install` --
see below), every future run is one command from `PROJECT/`:

```bash
./start.sh
```

Starts the backend (:8000) and frontend (:3000) together, streams both
logs interleaved with `[backend]`/`[frontend]` prefixes in one terminal, and
stops both cleanly on Ctrl+C. Run from Git Bash (or WSL/Linux/macOS) --
it's a bash script, not a PowerShell one.

### Port 8000 must be free

The backend listens on **8000** per the PRD. If something else on your machine is
already using it, `uvicorn` fails to bind and the app will not start — check with
`netstat -ano | grep :8000` (Windows) and stop the other process, or pass `--port`
and update `frontend/.env`'s `VITE_API_BASE_URL` to match.

### Backend

```bash
cd backend
python -m venv .venv --system-site-packages   # reuses globally-installed torch/transformers if present
.venv/Scripts/activate                         # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt

# Train the models (TF-IDF: ~2 min. BERT: ~1 hour on CPU -- see note below)
python -m training.train_tfidf
python -m training.train_bert

# Run the API
uvicorn main:app --reload --port 8000
```
Swagger docs: http://localhost:8000/docs

**About BERT training time:** `training/train_bert.py` now runs the PRD's full spec
by default — all 67,349 rows, 3 epochs. The same-night build originally subsampled
to 20,000 rows for 1 epoch to fit a hard CPU-only deadline (see
[`Challenges and Caveats/02`](../Challenges%20and%20Caveats/02-no-usable-gpu-cpu-training.md)
and [`/53`](../Challenges%20and%20Caveats/53-training-data-subsampled-for-cpu-time-budget.md)).
The full-spec retrain was first tried unattended on CPU (measured at ~12 hours) and
abandoned ~7.5 hours in, ~90% through epoch 2 of 3, in favor of a **free Google
Colab T4 GPU** — same script, `device=cuda` — which finished in **27.5 minutes
total**. See [`Challenges and Caveats/59`](../Challenges%20and%20Caveats/59-full-spec-retrain-on-cpu.md)
for the honest timing math and the pivot. If you don't have a GPU handy, a Colab
notebook running this same script is the fastest path — not CPU, even with time to
spare.

### Frontend

```bash
cd frontend
npm install
npm run dev
```
App: http://localhost:3000

### Or both at once, via Docker

```bash
docker compose up --build
```

Insights' optional AI polish works here too -- add `GROQ_API_KEY=...` to the
root `.env` (the file Docker Compose itself reads for variable substitution;
separate from `backend/.env`, which the non-Docker `uvicorn` path reads) and
it reaches the container at runtime only, never baked into the image.

## API contract

Base URL: `http://localhost:8000/api/v1`

| Endpoint | Method | Purpose |
|---|---|---|
| `/predict` | POST | Single-text sentiment prediction |
| `/batch` | POST | Up to 100 texts at once |
| `/insights` | POST | Root-cause themes, 2x2 priority grid, appreciation points for an already-classified batch (up to 20,000 rows) |
| `/metrics` | GET | BERT vs TF-IDF evaluation comparison |
| `/health` | GET | Model-loaded status check |
| `/auth/login` | POST | Demo JWT login (`admin` / `password123`) |

Full request/response schemas: see the PRD (section 11) or the live Swagger UI at
`/docs` once the backend is running.

## Evaluation results

| Metric | TF-IDF baseline | Fine-tuned BERT |
|---|---|---|
| Accuracy | 81.65% | **92.66%** |
| F1 score | 82.57% | **92.90%** |
| Precision | 79.96% | **91.48%** |
| Recall | 85.36% | **94.37%** |

BERT clears every PRD section 12.1 target (accuracy/F1 ≥91%, precision/recall ≥90%)
and beats TF-IDF by +11.01 points accuracy / +10.33 points F1 — now trained on the
PRD's actual full spec, all 67,349 rows for 3 epochs, not a subsample. (The
same-night build's original 20,000-row/1-epoch result, 91.63% accuracy / 91.81%
F1, remains in git history; see the caveats below for the full retrain story,
including why it finished on a free Colab GPU rather than the CPU box that ran
it for 7.5 hours first.) See
[`docs/evaluation_report.md`](docs/evaluation_report.md) for the full methodology,
generated — not hand-typed — from the real metrics produced by
`training/train_tfidf.py` and `training/train_bert.py`.

## Deployment

**Live:** [support-ticket-sentiment.vercel.app](https://support-ticket-sentiment.vercel.app) —
frontend on Vercel, backend on Render at
[sentiment-classifier-api-ubgz.onrender.com](https://sentiment-classifier-api-ubgz.onrender.com/api/v1/health).
Both free, no billing anywhere. BERT runs **in-process** on Render via a
dynamically-quantized ONNX export (~105MB vs ~418MB fp32, served by
`onnxruntime` + `tokenizers` — no torch, no transformers, no second host) —
see [`Challenges and Caveats/62`](../Challenges%20and%20Caveats/62-hf-spaces-pricing-change-onnx-fix.md)
for why this replaced the original Hugging-Face-Space-proxy plan.
Render's free tier sleeps after inactivity, so the first request after a
quiet period takes 20-60s to wake — expected, not broken.

Full step-by-step walkthrough to redeploy your own copy:
[`docs/deployment.md`](docs/deployment.md).

## Known limitations

This project is transparent about where it falls short of the PRD's original
spec and why, and about the sentiment model's real-world blind spots (training
on movie reviews, deploying for support tickets). Full writeups:
[`Challenges and Caveats/`](../Challenges%20and%20Caveats/) at the repo root.

## Tech stack

**Backend (local/training):** Python 3.13, FastAPI, Uvicorn, PyTorch, HuggingFace
Transformers & Datasets, scikit-learn, LIME, Pydantic, python-jose (JWT), pytest + httpx.
**Backend (deployed, Render):** the same FastAPI app, minus torch/transformers —
BERT inference runs via a quantized **ONNX** export served by `onnxruntime` +
`tokenizers`, which is what fits the whole app in a free 512MB host (see
[`Challenges and Caveats/62`](../Challenges%20and%20Caveats/62-hf-spaces-pricing-change-onnx-fix.md)).
**Frontend:** React 18, Vite, React Router v6, Tailwind CSS, framer-motion, Recharts,
Axios, cmdk (command palette), sonner (toasts).
