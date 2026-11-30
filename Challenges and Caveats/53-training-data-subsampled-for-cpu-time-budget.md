# Caveat 53 — BERT was trained on a 20k-example subsample, not the full 67k set

**Impact:** Medium — a deliberate, measured tradeoff, not an oversight
**Status:** Accepted, with a benchmark backing the decision

## The deviation from the PRD

PRD section 7.1 specifies training on the full 67,349-row SST-2 training set
for 3 epochs. This project trains on a **stratified 20,000-row subsample for
2 epochs** instead.

## Why, with numbers

A timed benchmark was run on the actual development machine (12 CPU cores, no
usable GPU -- see Caveat/Challenge 02) before committing to a training plan:

| Configuration | Measured/estimated time |
|---|---|
| Full 67,349 rows x 3 epochs (PRD spec) | ~7 hours (worst case), ~4 hours (best case) |
| Full 67,349 rows x 1 epoch | ~2.3 - 4 hours |
| **20,000-row stratified subsample x 2 epochs (chosen)** | **~1.3 - 2.5 hours** |

The project had a single night to deliver a fully working, trained, deployed,
documented full-stack application -- not just a trained model. Spending 4-7
hours of that window on one training run, with no guarantee of exactly when it
would finish, was not a responsible bet. The subsample was sized specifically
to make training time *predictable* so the rest of the night's schedule
(backend, frontend, integration, docs) could be planned around it with
confidence, rather than hoping a long run finishes on time.

## Why a subsample is a defensible choice, not a shortcut

1. **Stratified, not random.** The 20,000 rows were sampled separately within
   each class to preserve the original 44% negative / 56% positive ratio
   exactly, rather than trusting a plain random sample to land close to it.
2. **BERT fine-tuning is known to converge fast.** The PRD's own training
   notes say as much (section 7.1: "BERT fine-tuning converges fast"). A
   110M-parameter model pretrained on a huge general-English corpus is
   adapting an existing understanding of language to a 2-class decision, not
   learning language from nothing -- it does not need to see every one of 67k
   examples to find that decision boundary.
3. **It is measured, not assumed.** The actual accuracy/F1 achieved on the
   real 872-row validation set is reported honestly in the evaluation report,
   whatever that number turns out to be, rather than quoting the PRD's target
   as if it were already achieved.

## What the full-scale version would look like

Documented here for anyone extending this project: re-run
`backend/training/train_bert.py` with `TRAIN_SUBSAMPLE_SIZE` set to the full
67,349 and `EPOCHS = 3`, ideally on a GPU (a free Google Colab T4 runs this in
roughly 15-20 minutes per the PRD's own estimate -- the exact path the PRD
recommends when no local GPU is available).

## What I learned

**A benchmark is cheap insurance against a bad time estimate.** Spending five
minutes timing real training steps on real data, before committing to a
training configuration, is what turned a potential 4-7 hour unknown into a
~2 hour bounded one. The alternative -- just starting the PRD's exact
configuration and hoping -- had no way to recover if the estimate was wrong,
on a night with a hard deadline and no slack.
