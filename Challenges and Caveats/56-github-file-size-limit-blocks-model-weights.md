# Caveat 56 — GitHub cannot hold the fine-tuned BERT weights, which blocks a naive GitHub-based deploy

**Impact:** Medium — a real, concrete blocker for cloud deployment, with a
standard, working fix
**Status:** Resolved with a code change, not just a note

## The constraint

`model.safetensors`, BERT's saved weights, is **~418MB**. GitHub rejects any
file over 100MB in a normal push -- it is a hard limit, not a warning. A host
like Render that deploys by pulling this repository from GitHub therefore
cannot receive the trained model as a tracked file, the same reason
`.gitignore` already excludes it from local commits (see Challenge/Caveat 03).

Locally this is a non-issue: the weights exist on disk, produced by
`backend/training/train_bert.py`, and `BERTClassifier` just reads them from
`backend/saved_models/bert/`. Deployed from a git-based build, there is
nothing at that path at all.

## The fix

Host the weights somewhere built for hosting model weights -- Hugging Face
Hub, which is free for a public model repo -- and make `BERTClassifier` able
to load from either source:

1. `backend/training/push_to_hub.py` uploads the local `saved_models/bert/`
   directory to a Hub model repo, once, after training.
2. `BERTClassifier.__init__` now checks for a complete local directory
   first (the fast path, used by every local run including this project's
   own demo tonight) and falls back to `AutoModelForSequenceClassification
   .from_pretrained(BERT_HF_REPO_ID)` -- a Hub repo id read from an
   environment variable -- only when the local copy is absent. `transformers`
   handles the Hub download transparently; no custom download code was
   needed, only the source-selection logic.
3. `render.yaml` declares `BERT_HF_REPO_ID` as a dashboard-set environment
   variable, so the deployed backend downloads the real fine-tuned weights
   on first startup instead of running un-trained or failing to start.

## Why this is the standard answer, not a workaround

Splitting "code" (git) from "large binary artifacts" (a model/artifact
registry) is the normal shape of a real ML deployment, not a project-specific
hack -- the same reason MLOps tooling (DVC, MLflow's model registry, Hugging
Face Hub itself) exists. This project hits the same constraint any real BERT
deployment would and solves it the same way a production system would.

## What I learned

**A file-size limit encountered during local development (Caveat 03, why
`.gitignore` excludes the weights) and the same limit encountered during
deployment are the same constraint showing up twice, not two unrelated
problems.** Recognising that let the fix be designed once (local-first,
Hub-fallback loading) rather than bolted on separately for "running at home"
versus "running in the cloud."
