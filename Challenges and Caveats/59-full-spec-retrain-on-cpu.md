# Caveat 59 — Retraining BERT to the PRD's exact spec, now that the deadline is gone (CPU time: ~12 hours, not 2-4)

**Severity:** Informational
**Hit at:** Revisiting the project after the original same-night deadline, with explicit sign-off to spend real compute time
**Status:** In progress — this entry will be updated with final numbers on completion

## What changed

[Caveat 53](53-training-data-subsampled-for-cpu-time-budget.md) cut BERT
training to a stratified 20,000-row subsample for 1 epoch (instead of the
PRD's full 67,349 rows for 3 epochs) to fit a same-night, CPU-only deadline.
That run still cleared every PRD target (91.63% accuracy, 91.81% F1). With
the deadline lifted, the honest next step is to actually run the PRD's
original spec rather than leave the documented shortcut as the final answer.

## The timing estimate was wrong, and here's the correct math

The PRD (section 13.3) estimates full BERT fine-tuning at "~2-4 hours" on
CPU. That estimate does not hold on this machine. The measured 20k-row/1-epoch
run (caveat 53) took **70.4 minutes for 625 steps** — 6.76 seconds/step on
this machine's 6-core/12-thread CPU with `torch.set_num_threads(12)`.

The full spec is 67,349 rows × 3 epochs = 2,105 steps/epoch × 3 = 6,315 steps.
At the same measured per-step cost:

```
6,315 steps × 6.76 s/step ≈ 42,700 s ≈ 711 minutes ≈ ~11.9 hours
```

This is run as an unattended background process rather than cut back down to
fit a shorter window a second time — the point of this retrain is to actually
produce the number the PRD originally specified, not a slightly-larger
subsample with the same disclaimer attached.

## Reliability change made for an unattended multi-hour run

`training/train_bert.py` now checkpoints the model + tokenizer to
`saved_models/bert_checkpoint/` after every epoch (overwritten each epoch, so
disk use stays at one checkpoint), not only at the very end. A run this long
should not lose 8 hours of work to a crash, a reboot, or an interrupted
session between epoch 2 and epoch 3.

## Result

*(filled in once the run completes — see `saved_models/bert/training_log.json`
and `GET /api/v1/metrics` for the live numbers; the 20k/1-epoch figures above
remain in the repo's git history as the originally-reported result)*

## What I learned

**A measured number from a smaller run is the correct way to estimate a
bigger one — "the PRD says 2-4 hours" is not.** The PRD's estimate was written
once, in the abstract, before any training had actually happened on this
specific machine. The project's own prior run (caveat 53) was sitting right
there with a real steps/second figure that made a 3x-more-data, 3x-more-epochs
extrapolation a one-line calculation instead of a guess.
