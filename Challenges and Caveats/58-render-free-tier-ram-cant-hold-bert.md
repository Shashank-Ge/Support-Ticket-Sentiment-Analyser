# Caveat 58 — Render's free-tier RAM can't hold BERT, so inference moved to a free Hugging Face Space

**Impact:** Medium — a real constraint on the all-free deployment plan, with
a standard, free fix
**Status:** Resolved with a code change

## The constraint

Render's free web service plan gives 512MB RAM and 0.1 CPU. `bert-base-uncased`'s
weights alone are ~440MB once loaded into memory, before counting
`torch`/`transformers`' own overhead, activation tensors, or anything else
the FastAPI process needs (the TF-IDF pipeline, uvicorn, the rate limiter).
Loading BERT directly inside Render's process — which is what Caveat 56's
fix did, downloading the weights from the Hugging Face Hub at startup instead
of from a git repo — solved the *file-size* problem but not this one: the
weights still end up in Render's 512MB regardless of where they were
downloaded from.

This was caught before deploying, not after: the goal was an entirely free
stack (Hugging Face for the model, Render for the API, Vercel for the
frontend, explicitly no billing anywhere), and a host likely to OOM-kill the
process on the first real request is not a working deployment, free or not.

## The fix

Move BERT inference itself off Render, onto a Hugging Face Space — a second,
free hosting product, distinct from the Hub used in Caveat 56. Spaces'
free CPU tier is 2 vCPU / 16GB RAM: plenty for one BERT-base forward pass at
a time, and a Docker Space is exactly a container running whatever HTTP
service you give it.

1. `hf_space/` is a second, standalone FastAPI app — not a copy of the main
   backend, a deliberately small one — that loads BERT from the Hub repo
   (Caveat 56's artifact) and exposes `/predict`, `/predict_proba`, and
   `/explain_attention` over HTTP, guarded by a shared-secret header so a
   stranger who finds the URL cannot spend its free quota.
2. `backend/models/bert_remote.py` is a `BERTRemoteClassifier` that
   implements the exact same interface as `BERTClassifier` (`.predict`,
   `.predict_batch`, `.predict_proba`, `.explain_attention`) but calls the
   Space over HTTP instead of running the model. Every router and
   `backend/explain.py` is unchanged — they ask `model_registry` for "bert"
   and get back something that answers identically either way.
3. `backend/model_registry.py` picks the remote proxy when `BERT_SPACE_URL`
   is set, and only imports `backend.models.bert_classifier` (which imports
   torch) otherwise — so Render's backend never even attempts to import
   torch, which is what let `requirements-render.txt` drop it entirely.
4. `render.yaml`'s `buildCommand` shrank from installing CPU-torch plus the
   full requirements set to a single `pip install -r requirements-render.txt`
   — the practical proof that the heavy dependency actually left this
   service, not just moved to a different line of config.

## Why this is the standard answer, not a workaround

Splitting a thin API layer from a dedicated model-serving process is a
normal shape for a production ML system (it is, for instance, what a
sidecar inference server or a model-serving platform like Triton or
TorchServe exists to formalize) — this project hits the free-tier version of
the same problem a real deployment hits at any scale: the thing that serves
requests and the thing that runs a large model have very different resource
profiles, and pretending they are one process works only until the model
gets big enough not to fit.

## What I learned

**Solving "the artifact is too big for git" (Caveat 56) is not the same
claim as "the artifact fits in the process that will run it," even though
both are triggered by BERT's size and both involve Hugging Face.** The first
is about where bytes are stored; the second is about where compute and
memory are spent at request time. Hugging Face Hub (storage) and Hugging
Face Spaces (compute) are different products for exactly that reason, and
conflating them — assuming "it's on Hugging Face now" had already solved
both problems — is the mistake this caveat exists to name.
