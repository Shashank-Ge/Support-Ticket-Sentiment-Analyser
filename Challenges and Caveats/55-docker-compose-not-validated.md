# Caveat 55 — docker-compose was written but not validated end-to-end

**Impact:** Low — a stretch goal (PRD S2/S3), not a core deliverable
**Status:** Honest, not hidden

## The gap

`docker-compose.yml`, `backend/Dockerfile`, and `frontend/Dockerfile` are all
written, reviewed, and follow standard, defensible patterns (multi-stage frontend
build, model weights mounted from the host rather than baked into the image,
healthcheck-gated startup ordering). They were **not** actually built and run
end-to-end: Docker Desktop's CLI is installed on this machine but its daemon was
not running, and starting it plus doing a real build (installing torch and
transformers inside a fresh container -- a non-trivial download and build step)
was judged not worth the remaining time against a stretch goal, with the core
deliverables (both trained models, the API, the frontend) already verified
working end-to-end outside Docker.

## Why this is being stated plainly

Every other claim in this project's documentation is backed by something that
was actually run and checked: TF-IDF and BERT's metrics are measured, not
assumed; the API was curl-verified live, not just unit-tested; the notebooks are
executed, not hand-typed. Docker is the one piece that stops at "this should
work" rather than "this was confirmed to work," and the difference matters
enough to say so rather than let the Dockerfiles' presence imply otherwise.

## What I learned

**"It's written" and "it runs" are different claims**, and a deliverable with a
hard deadline needs an honest marker for which one applies to each piece. For
every core requirement in this project, that marker is "it runs" -- this is the
one exception, confined to a stretch goal rather than anything load-bearing to
the main presentation.
