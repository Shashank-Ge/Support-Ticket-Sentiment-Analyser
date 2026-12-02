# Caveat 59 — Retraining BERT to the PRD's exact spec, now that the deadline is gone (CPU time: ~12 hours, not 2-4)

**Severity:** Informational
**Hit at:** Revisiting the project after the original same-night deadline, with explicit sign-off to spend real compute time
**Status:** Resolved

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

The CPU run described above was actually started and ran unattended overnight
as planned — it reached step 1895/2105 (90%) of epoch 2/3, roughly 7.5 hours
in, with per-step timing matching the estimate almost exactly (epoch 1 took
227.5 minutes against a ~227-minute-per-epoch extrapolation above). At that
point it was deliberately stopped, mid-epoch, rather than let run its
remaining ~4-5 hours: a free Google Colab T4 GPU session was available, and
running the *identical* script (`training/train_bert.py`, unmodified —
`device="cuda"` instead of `"cpu"`) against the same 67,349-row/3-epoch spec
finished in **27.47 minutes total** (8.8 / 9.13 / 9.15 minutes per epoch).
Final numbers, on the real 872-row SST-2 dev split:

| Metric | Value |
|---|---|
| Accuracy | 92.66% |
| F1 score | 92.90% |
| Precision | 91.48% |
| Recall | 94.37% |

All comfortably above the PRD's targets (accuracy/F1 ≥91%, precision/recall
≥90%), and above the original same-night 20k/1-epoch result (91.63%/91.81%)
on every metric except raw precision, which traded a couple of points for a
real jump in recall (92.12% → 94.37%) — consistent with training on the full,
class-balanced 67k rows instead of a subsample.

The quantized ONNX export actually served in production
(`backend/training/export_onnx.py`'s output, pushed to the
`BERT_ONNX_REPO_ID` Hub repo and downloaded fresh for this check) was
independently re-measured against the same dev split rather than trusted on
the training script's word alone: accuracy 92.78%, precision 92.62%, recall
93.24%, F1 92.93% — within the same small quantization-direction shift
(precision down a little, recall up a little) already documented in
[Caveat 62](62-hf-spaces-pricing-change-onnx-fix.md), confirming the deployed
artifact performs in the same range as the fp32 numbers above.

## What I learned

1. **A measured number from a smaller run is the correct way to estimate a
   bigger one — "the PRD says 2-4 hours" is not.** The PRD's estimate was
   written once, in the abstract, before any training had actually happened
   on this specific machine. The project's own prior run (caveat 53) was
   sitting right there with a real steps/second figure that made a
   3x-more-data, 3x-more-epochs extrapolation a one-line calculation instead
   of a guess. That math was also accurate: the CPU run's real epoch-1 time
   (227.5 min) landed almost exactly on the ~227 min/epoch estimate above.
2. **A free GPU should have been the first thing tried, not the last.**
   Measuring CPU time carefully (point 1) made the ~12-hour CPU estimate
   *correct*, but correct is not the same as *worth doing*. A free Colab T4
   GPU session was sitting one notebook away the entire time and ran the
   exact same spec in under half an hour — roughly 26x faster than the CPU
   estimate. The CPU run was not a mistake to have started (it was the
   original plan, with a checkpoint-per-epoch safety net in case no GPU
   turned out to be available), but letting it run 7.5 hours before reaching
   for the GPU cost real wall-clock time that a five-minute "is a free GPU
   available right now" check at the start would have saved entirely.
3. **Don't trust a claimed result without checking what's actually checkable.**
   The final numbers above were reported by the Colab session, not generated
   on this machine — so before writing them into this project's permanent
   docs, the one thing that *could* be independently verified here (the
   quantized ONNX artifact that was actually pushed to the Hub and that
   production actually serves) was downloaded fresh and re-evaluated against
   the real dev set rather than taken on faith. It landed in the same range,
   which is what turned a plausible-sounding report into a checked one.
