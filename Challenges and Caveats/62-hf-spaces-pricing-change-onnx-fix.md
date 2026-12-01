# Caveat 62 — Hugging Face made free CPU Spaces PRO-only; fixed by quantizing BERT to ONNX instead of hunting for another host

**Severity:** Medium — broke a documented "fully free, 3 services" deployment
plan; resolved with a better architecture, not a workaround
**Status:** Resolved

## What happened

[Caveat 58](58-render-free-tier-ram-cant-hold-bert.md) moved BERT inference
off Render onto a free Hugging Face Space, because Render's free 512MB RAM
cannot hold bert-base-uncased's ~440MB of fp32 weights alongside
torch/transformers' own overhead. That plan was re-executed months later —
`hf_space.deploy_space` — and failed immediately:

```
huggingface_hub.errors.HfHubHTTPError: Client error '402 Payment Required'
...
Static Spaces are free for everyone, but hosting Gradio and Docker Spaces on
free cpu-basic requires a PRO subscription.
```

Hugging Face's pricing changed since caveat 58 was written: only **static**
(no-backend) Spaces are free now. Any Space that runs code — Docker or
Gradio — requires a paid PRO subscription. The entire "three free services,
zero billing anywhere" premise this project's deployment docs were built on
no longer holds for the Space half of it.

## Why the obvious fallback (find a different free host) was rejected

The instinct here is to go shopping for another always-free Docker host.
That was tried first, and rejected: every option that still looked free on
paper either (a) required creating a new account with a card on file even
for "free tier" usage, which is explicitly off the table for this project, or
(b) was an obscure, unverified platform not worth betting a presentable
project's live URL on. Searching harder for a free *host* was treating the
symptom.

## The actual fix: remove the reason a second host was needed at all

Caveat 58's real finding was never "BERT needs its own server" — it was "the
**footprint** of serving BERT (torch + transformers + 440MB fp32 weights)
does not fit in 512MB." That footprint is attackable directly:

1. **`backend/training/export_onnx.py`** exports the fine-tuned checkpoint to
   ONNX, then dynamically quantizes every MatMul/Gemm weight to INT8: **417.8MB
   → 105.1MB** (25% of the original). The export wrapper also returns the last
   transformer layer's raw attention tensor as a second graph output
   specifically so `explain_attention` (stretch goal S1) survives the move —
   not just the core prediction path.
2. **`backend/models/bert_onnx_classifier.py`** implements the exact same
   `.predict` / `.predict_batch` / `.predict_proba` / `.explain_attention`
   interface as `BERTClassifier`, but serves it with `onnxruntime` +
   the standalone `tokenizers` library. Neither depends on torch or
   transformers, which is what actually removes the heavy dependency stack
   from the deployed process — not a smaller model file on its own.
3. Verified on the real 872-row SST-2 dev split before shipping, not just
   eyeballed on a few examples: **92.20% accuracy / 92.13% F1**, matching
   (fractionally exceeding) the un-quantized PyTorch checkpoint's 91.63% /
   91.81%. Quantization cost nothing measurable here.
4. Distribution reuses caveat 56's established pattern exactly: the
   quantized file (105MB) is still over GitHub's 100MB limit, so it is
   pushed to a Hugging Face Hub **model** repo (free, no Spaces pricing
   involved) via `push_onnx_to_hub.py`, and `BERTOnnxClassifier` downloads it
   once at boot via `BERT_ONNX_REPO_ID`, the same way `BERTClassifier`
   already did for the full-size weights.
5. `model_registry.py` tries `BERT_SPACE_URL` first (untouched, for anyone
   who does have a paid Space), then `BERT_ONNX_REPO_ID`, then the local
   full-fidelity PyTorch model — so local development (which wants the real
   model for training/iteration, not the quantized one) is completely
   unaffected.

The result needs **no second compute host at all** — a strictly simpler
architecture than the Space-proxy design it replaces, not merely a
same-complexity substitute.

## What I learned

1. **A pricing change on a dependency you don't control is still your
   problem to re-solve, not a reason to degrade scope.** The free-Spaces
   assumption was reasonable when caveat 58 was written; it stopped being
   true later, and the fix was to re-examine the actual constraint rather
   than treat the original design as fixed and go looking for a patch around
   it.
2. **Solve root causes, not their first symptom.** "BERT needs a second free
   host" was already the fix to a *symptom* (RAM pressure); the underlying
   cause (torch + transformers + fp32 weights being heavy) was still sitting
   there waiting to bite again the moment the symptom's fix stopped being
   free. Quantization + a lighter runtime closes the actual gap.
3. **Measure the thing that would actually break, not a proxy for it.**
   "Does it still predict sensibly on five examples" would have shipped a
   model with an unverified masking edge case; running the full dev-set
   evaluation (the same measurement standard this project already holds
   every other reported number to) is what turned "looks fine" into "92.20%,
   measured."
