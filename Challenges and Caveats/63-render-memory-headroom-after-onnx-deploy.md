# Caveat 63 — the ONNX deploy worked, but sat at 88% of Render's free RAM; trimmed back for headroom

**Severity:** Low — not a failure, a safety margin the first deploy didn't have
**Status:** Resolved

## What happened

The quantized-ONNX fix in [Caveat 62](62-hf-spaces-pricing-change-onnx-fix.md)
deployed successfully to Render on the first real attempt — `/health` showed
both models loaded, `/predict` and `/explain/attention` both returned correct
results in production. But Render's own memory metrics for that instance
showed RSS at **449MB of the 512MB free-tier limit (88%)** shortly after
serving a couple of requests. Working is not the same claim as "has enough
headroom to survive a slightly bigger request without an OOM kill" — this
was worth closing before calling the deploy done.

## Two real, measured contributors, both fixed

**1. Three serving-path modules were importing the full `datasets` library
for two string constants.** `backend/models/bert_classifier.py`,
`bert_onnx_classifier.py`, `tfidf_baseline.py`, and `backend/explain.py` all
imported `label_to_name` / `LABEL_NAMES` from `backend/data/data_loader.py`
— which does `from datasets import load_dataset` at module level, pulling in
HuggingFace `datasets` and its dependency tree (pyarrow included) into every
request-serving process. Measured in isolation: **+39MB RSS** just from that
import, to read two constants (`["Negative", "Positive"]`).

Fix: moved `LABEL_NAMES` and `label_to_name` into a new `backend/labels.py`
with zero dependencies. `data_loader.py` re-exports both (so training code's
existing imports are untouched) but the four serving-path modules now import
directly from `backend.labels`, and `datasets` was removed from
`requirements-render.txt` entirely — nothing on Render's serving path needs
it any more.

**2. onnxruntime's default CPU memory arena pre-grows and keeps chunks.**
The default arena allocator rounds each allocation up to the next power of
two and retains the pool for reuse across requests — a reasonable trade for
a high-throughput service with RAM to spare, and the wrong one at 88% of a
hard 512MB ceiling. `bert_onnx_classifier.py` now constructs the session with
`arena_extend_strategy: kSameAsRequested` (allocate exactly what's asked,
don't pre-grow) and enables arena shrinkage, trading a small amount of speed
for a allocator that gives memory back instead of hoarding it.

## What I learned

1. **"It works in production" and "it has margin in production" are
   different claims**, the same lesson as caveat 55's build-vs-run distinction
   — a health check passing and a few manual requests succeeding does not
   rule out a near-miss that a slightly heavier request pattern would turn
   into an OOM kill. Pulling the actual memory metrics (not just the HTTP
   response) after the first successful deploy is what surfaced this.
2. **An import's cost is not visible from reading the one line that uses
   it.** `from backend.data.data_loader import label_to_name` reads as
   "import a function" — it is actually "import a function, and also load
   HuggingFace's dataset-loading stack as a side effect," which nothing in
   that line of code suggests. Measuring (`import X; check RSS before/after`)
   found this in minutes; it would not have been found by reading the import
   list and reasoning about what each name "should" cost.
