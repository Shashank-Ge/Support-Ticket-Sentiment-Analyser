# Challenge 08 — Two explainability bugs that failed silently instead of loudly

**Severity:** Medium (both were caught immediately by testing the real endpoints
before telling the user the feature was ready, not by chance)
**Hit at:** Hour 3, building the S1 (attention) and S2 (LIME) stretch goals
**Status:** Resolved, with regression tests added specifically to catch a repeat

## Bug 1 — attention extraction returned nothing, and did not say why

**What happened:** `model(**encoded, output_attentions=True)` followed by
`output.attentions[-1]` crashed with `IndexError: tuple index out of range`.

**Why:** `transformers` 5.x defaults every model to the `sdpa` attention
implementation (PyTorch's fused `scaled_dot_product_attention` kernel) unless
told otherwise. SDPA computes attention without ever materialising the
per-head probability matrix as a separate tensor -- that is the whole point of
the fused kernel, it is faster specifically because it skips that
intermediate. So `output_attentions=True` on the default implementation does
not raise and does not warn; it just returns an **empty tuple**, because there
is genuinely nothing to return.

**The dangerous part:** this fails exactly where a real bug could hide
undetected. A lazier version of this code might have written
`output.attentions[-1] if output.attentions else None` and quietly skipped the
whole feature, or caught the exception generically and returned an empty
token list with a 200 status -- "working" by never crashing, while silently
explaining nothing.

**Fix:** load the model with `attn_implementation="eager"`, the
non-fused implementation that does keep attention weights around. This is
mathematically the identical computation (same formula, just not kernel-fused),
so predictions and confidence scores are byte-for-byte unaffected -- verified
by re-running the existing prediction tests after the change. Only the
explainability path depends on this; it was applied in `BERTClassifier.__init__`
so both the prediction and explanation paths share one loaded model rather
than keeping two.

## Bug 2 — LIME raised `KeyError: 0` only for Negative predictions

**What happened:** `explanation.as_list(label=predicted_label_id)` worked
perfectly on every Positive example tested, then threw `KeyError: 0` the
moment a Negative one was tried.

**Why:** `LimeTextExplainer.explain_instance(...)` has a `labels` parameter
that defaults to `(1,)` -- it only computes a local explanation for class
index 1 ("Positive") unless told otherwise. `explanation.local_exp` is a dict
keyed by label index, and if label 0 was never requested, it is simply not a
key in that dict. The failure mode is not "wrong answer", it is "no answer for
half of all possible inputs", and nothing about the first few (positive)
tests would ever have revealed it.

**Fix:** compute the predicted label *before* calling `explain_instance`
(a one-line reorder), then pass `labels=(predicted_label_id,)` explicitly, so
LIME is always asked to explain the label that was actually predicted rather
than whichever one its own default happens to be.

## Why both bugs are grouped in one entry

They share the same shape: a library made a reasonable-sounding default
choice (fuse attention for speed; only explain the positive class by default),
and that default was silently wrong for exactly the inputs that did not
resemble whatever the library's own author had in mind first. Neither bug
produced a wrong number -- both produced **no number at all**, for a specific,
unannounced subset of inputs.

## What I learned

1. **Test both classes, not just the one that happens to work first.** The
   LIME bug specifically would never have been caught by testing only
   positive examples -- and "test a positive and a negative example" is now a
   parametrized test (`test_explain_lime_tfidf_covers_both_labels`) precisely
   so this cannot regress silently.
2. **An empty result and a missing result are both failures that deserve a
   loud error, not a quiet pass.** The regression test for attention
   specifically asserts the token list is non-empty and that at least one
   non-special token has positive weight -- a weaker test (just "status code
   200") would have passed even with the SDPA bug still present, as long as
   the code happened not to crash on that particular input.
3. **Read what a library's default actually does, not what it sounds like it
   does.** "Explain the model's prediction" sounds like it should explain
   *the* prediction, not implicitly *the positive class specifically* --
   `labels=(1,)` is a reasonable default for a binary sentiment demo (most
   tutorials predict "is this positive") but a silent trap for a tool meant to
   explain whichever class actually won.
