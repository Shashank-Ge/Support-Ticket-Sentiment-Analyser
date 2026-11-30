# Caveat 52 — GLUE's `test` split has no labels, so all metrics use the dev split

**Impact:** Low — handled correctly, but it is a trap worth documenting
**Status:** Understood and worked around by design

## The finding

SST-2 ships three splits. Inspecting them revealed:

```
train        67349 rows   labels {0: 29780, 1: 37569}
validation     872 rows   labels {0: 428,   1: 444}
test          1821 rows   labels {-1: 1821}        <-- all -1
```

Every single label in the `test` split is `-1`. That is not a third sentiment class —
`-1` is a sentinel value meaning **"withheld"**.

## Why the labels are hidden

GLUE is a public **leaderboard**, not just a dataset. If the test answers were
published, anyone could tune their model against the final exam until it scored well
on those specific 1,821 sentences — which measures memorisation of the test set, not
language understanding. So GLUE withholds them: you submit predictions to their
evaluation server and it returns your score.

This is a deliberate and well-established defence against a failure mode called
**test-set leakage**.

## The consequence for this project

The `test` split is **unusable for evaluation here** — accuracy cannot be computed
without ground truth to compare against. Any metric calculated on it would be
meaningless.

So the project follows the PRD's own specification, which correctly says every metric
is measured on the **"GLUE SST-2 dev split"** — `dev` and `validation` being two
names for the same 872 rows, which *do* have real labels.

**The rule applied throughout:** train on `train`, report every number on
`validation`, ignore `test` entirely.

## The trap this avoids

Evaluating on `test` would not have thrown an error. Scikit-learn would have
cheerfully compared predictions of `0`/`1` against ground truth of `-1`, found zero
matches, and reported an accuracy near **0%** — alongside a confusing warning about
labels that appear in the truth but never in the predictions.

That failure mode looks exactly like a catastrophically broken model. The debugging
instinct would be to go hunt for a bug in the training loop, the tokeniser, or the
label mapping — none of which would have anything wrong with them. Hours lost to a
one-line mistake in which variable was passed to the metric function.

## What I learned

1. **Inspect your labels, not just your features.** A single `Counter()` over the
   label column surfaced this in seconds. It is now a standing habit: before
   training anything, print the shape, the dtypes, *and* the distribution of the
   target variable.
2. **"Test set" is not a universal term.** In a tutorial it usually means "data with
   labels you held back." On a benchmark leaderboard it means "data whose labels you
   are not allowed to have." Same word, incompatible meanings — and the code does
   not warn you which one you are holding.
3. **A 0% score is a data bug, not a model bug.** A genuinely broken model lands
   near the majority-class rate (~51% here), because even random guessing gets about
   half right on a balanced binary task. Scores far *below* chance almost always
   mean the labels are misaligned, not that the model is bad.
