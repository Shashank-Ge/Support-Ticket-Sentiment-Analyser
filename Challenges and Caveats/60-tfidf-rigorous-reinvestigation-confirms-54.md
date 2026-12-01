# Caveat 60 — A more rigorous TF-IDF re-investigation confirms caveat 54, and is reported instead of a better-looking number

**Severity:** Low (methodology note, not a defect)
**Hit at:** Revisiting the TF-IDF baseline after the deadline pressure of caveat 54 lifted
**Status:** Investigated properly; shipped pipeline unchanged

## The question this re-opens

[Caveat 54](54-baseline-under-target-honest-reporting.md) found that the TF-IDF
baseline (81.65% dev accuracy) misses the PRD's 83% target, and that a
hyperparameter search (tuning `C`/`min_df` on a single held-out 10% slice of
the *training* data) made the dev score *worse*, not better — a sign of a
real train/dev distribution shift in SST-2 (train = short treebank fragments,
dev = full sentences), not insufficient tuning effort. With the deadline
pressure gone, this was worth re-testing properly: was 54's finding a fluke
of a weak search, or real?

## A stronger methodology this time

Caveat 54 used one held-out slice. This time: **5-fold stratified
cross-validation on the training split only** (dev never touched during
selection), comparing five architecturally different candidates, not just
regularisation knobs:

| Candidate | CV accuracy (train-only) |
|---|---|
| A — word(1,2) + LogisticRegression *(current shipped config)* | 86.88% |
| B — word(1,3) + LogisticRegression | 87.33% |
| C — word(1,2) + char(3,5) n-grams + LogisticRegression | 89.69% |
| D — word(1,2) + calibrated LinearSVC | 88.11% |
| **E — word+char union + calibrated LinearSVC** | **91.43%** ← CV winner |

By every standard model-selection rule, **E** is the correct pick: it has the
highest cross-validated training accuracy, by almost 5 points over the
shipped config, using two genuinely different techniques (character n-grams,
a different classifier family) rather than a regularisation retune.

## What happened when the CV winner was scored on the untouched dev set

| Candidate | Dev accuracy | Dev F1 |
|---|---|---|
| A — shipped config | **81.65%** | **82.57%** |
| B | 81.19% | 82.25% |
| C | 82.22% | 83.17% |
| D | 80.05% | 81.25% |
| **E — the CV winner** | **81.42%** | 82.16% |

The model that cross-validation says is almost 5 points better is **worse on
dev than the shipped baseline.** This is caveat 54's finding, replicated with
a materially stronger search — it is not an artefact of a weak first attempt.

## Why the shipped pipeline (A) was not changed

**C scores higher on dev than A (82.22% vs 81.65%) — and was not selected,
on purpose.** Picking C now, after seeing this table, would be the exact
mistake caveat 54 exists to name: choosing a model because it looks better on
the evaluation set, after the fact. The only legitimate selection signal is
the train-only CV column, and that column says E, not C. Since E measurably
loses to the already-shipped A on the held-out data, the honest action is to
change nothing — not to quietly swap in whichever row happens to look best
in the second table.

This is a stricter standard than most projects apply, and it is deliberately
stricter here: the entire value of this baseline's number is that it is a
genuine, un-peeked-at measurement. A baseline whose hyperparameters were
selected by trying five things and keeping the best dev score is not honestly
better than one whose hyperparameters were fixed before the dev set was
scored at all — it just has a bigger number attached.

## What I learned

1. **A stronger search can reproduce a counter-intuitive finding more
   convincingly than the original search did.** Five-fold CV across five
   architecturally distinct pipelines is a much harder bar to clear than one
   held-out slice over one hyperparameter — and the train/dev mismatch cleared
   it anyway, in the same direction, with a bigger gap.
2. **"We investigated further and confirmed our own result" is a legitimate,
   reportable outcome.** It is tempting to treat a re-investigation as having
   failed if it doesn't produce a new, better number. It didn't fail — it
   raised confidence in caveat 54's claim from "one experiment" to "replicated
   under a harder test."
3. **The failure mode this guards against has a specific shape: it looks like
   diligence.** Running a bigger, more careful search and then reporting
   whichever candidate scores best on the thing you're graded on is easy to
   mistake for rigor. The actual rigorous step is fixing the selection rule
   (train-only CV) *before* looking at the second table, and then holding to
   it even when the second table is sitting right there with a better number
   in it.
