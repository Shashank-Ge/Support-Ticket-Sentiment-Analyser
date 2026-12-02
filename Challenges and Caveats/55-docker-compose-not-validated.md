# Caveat 55 — Docker images build and run; one real gap found (see Caveat 66) and one honest limitation remain

**Impact:** Low — build and runtime are both now verified end-to-end; the
one remaining gap is a known, documented limitation, not a bug
**Status:** Resolved — runtime verified for real, see "Final result" below

## Current, accurate state

This caveat originally said Docker was untried. That changed: `docker compose
build` was run for real, a real build-context bug was found and fixed
(Challenge 07), and both images built successfully from the project's actual
Dockerfiles --

```
project-backend:latest   1.37GB
project-frontend:latest  311MB
```

Attempting to then run those images (`docker run`) collided with a live local
demo for memory, and an over-aggressive attempt to free that memory corrupted
Docker Desktop's WSL2 virtual disk -- a real incident, fully written up in
Challenge 09. Runtime validation was not completed after that, and repairing
Docker Desktop's VM was deliberately left for later rather than pursued
under the deadline.

## What this does and does not mean

- **Does mean:** the Dockerfiles and docker-compose.yml are real, checked,
  working build configuration -- not aspirational boilerplate.
- **Does not mean:** `docker compose up` has been confirmed to serve working
  traffic end-to-end on this machine, at this time.

## Final result -- runtime actually verified

Docker Desktop was started cleanly (no force-kill this time -- see Challenge
09's lesson applied), and `docker compose build` / `up -d` were run for real,
after fixing the two real bugs documented in
[Caveat 66](66-docker-compose-build-arg-and-missing-dockerignore.md):

```
sentiment-backend    Up (healthy)   0.0.0.0:8000->8000/tcp
sentiment-frontend    Up             0.0.0.0:3000->3000/tcp
```

`GET /api/v1/health` -> `{"status":"healthy","bert_model_loaded":true,
"tfidf_model_loaded":true,"version":"1.0.0"}`. `GET /api/v1/predict` returned
a real classification. `GET http://localhost:3000` returned 200 and served
the frontend. `docker compose down` stopped both containers cleanly.

**One honest gap found during this verification, not hidden:** the backend
container volume-mounts `backend/saved_models/` from the host (by design --
see the top of `docker-compose.yml`), and the host's `saved_models/bert/`
directory still holds the *original* 20,000-row/1-epoch PyTorch checkpoint
(91.63% accuracy) -- not the final 67,349-row/3-epoch result from
[Caveat 59](59-full-spec-retrain-on-cpu.md). That final result was trained
on a free Colab GPU and only ever exists as a quantized ONNX export pushed
straight to the Hugging Face Hub (see `notebooks/colab_gpu_retrain.py`) --
nothing downloaded it back to this machine as a full-precision checkpoint,
so there was nothing newer to volume-mount in. Concretely: this Docker
container's `/api/v1/metrics` reports the new 92.66% number (it just reads
`metrics_report.json`, which was updated), but a real `/predict` call against
this specific container is actually served by the *old* 91.63% BERT weights
-- a real metrics/reality mismatch, local-Docker-only. Production does not
have this gap: Render never had a local checkpoint to begin with and always
downloads the current `BERT_ONNX_REPO_ID` Hub artifact fresh at startup, so
it serves the actual new weights. Fixing this locally would mean either
running `training/train_bert.py` again on this machine (hours, see Caveat
59) or writing a loader for the ONNX artifact into the local dev path, which
wasn't attempted here -- documented as a known limitation instead of
quietly worked around.

## What I learned

1. Carried over from the original version of this caveat, and reinforced
   rather than contradicted by what happened next: **"it builds" and "it
   runs" are different claims**, and so is "it ran once" versus "it runs
   now" -- state changes, and a caveat has to track what is actually true at
   the moment it is read, not what was true when it was first written. This
   file was rewritten rather than left stale as the facts underneath it
   changed three times across one project.
2. **A volume mount makes the container only as current as whatever's on the
   host.** Mounting `saved_models/` instead of baking weights into the image
   was the right call for a model that gets retrained independently of the
   application code (see the top of `docker-compose.yml`) -- but it also
   means the container's view of "the current model" silently depends on
   what happened to be sitting on the host's disk, which can quietly drift
   out of sync with what the real deployment (Render, pulling fresh from the
   Hub every start) is actually serving. Worth checking explicitly rather
   than assuming "the container is healthy" means "the container is
   current."
