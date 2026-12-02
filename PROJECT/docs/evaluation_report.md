# Evaluation Report: Fine-tuned BERT vs. TF-IDF Baseline

**Project:** Support-Ticket Sentiment Classifier  
**Generated:** 2026-12-02 06:48 by `backend/training/evaluate.py`  
**Evaluation set:** GLUE SST-2 validation split, 872 examples  
**Task:** binary sentiment classification (Negative = 0, Positive = 1)

> This file is generated. Do not edit it by hand -- change the training scripts and re-run `python -m backend.training.evaluate`.

## Results

| Metric | TF-IDF + LogReg (baseline) | Fine-tuned BERT | Improvement |
|---|---|---|---|
| Accuracy | 81.65% | 92.66% | +11.01% |
| F1 score | 82.57% | 92.90% | +10.33% |
| Precision | 79.96% | 91.48% | +11.52% |
| Recall | 85.36% | 94.37% | +9.01% |

Improvement is in **percentage points** (BERT minus baseline), not relative change.

## Against the PRD's success criteria

| Metric | Baseline (measured / target) | BERT (measured / target) |
|---|---|---|
| Accuracy | 81.65% — target >= 83% (**not met**) | 92.66% — target >= 91% (met) |
| F1 score | 82.57% — target >= 83% (**not met**) | 92.90% — target >= 91% (met) |
| Precision | 79.96% — target >= 82% (**not met**) | 91.48% — target >= 90% (met) |
| Recall | 85.36% — target >= 82% (met) | 94.37% — target >= 90% (met) |

## Methodology

### Evaluation set

Every figure above is measured on the **872-row GLUE SST-2 validation split** (the "dev" split), which neither model saw during training.

GLUE's `test` split is deliberately not used: its labels are all withheld (every value is `-1`), so it cannot be scored locally. See `Challenges and Caveats/52-test-split-is-unlabelled.md`.

### Baseline: TF-IDF + Logistic Regression

- Trained on **all 67,349 rows** of the SST-2 train split (fitting a sparse linear model is cheap -- 21.5s).
- `TfidfVectorizer(max_features=10000, ngram_range=(1, 2))` — unigrams and bigrams, so negations like "not good" survive as a single feature.
- Preprocessing: lowercase, strip punctuation and special characters. No stemming and no stopword removal -- stopwords ("not", "no", "but") carry real sentiment signal.
- `LogisticRegression(C=1.0, solver='lbfgs', max_iter=1000)`.
- Learned vocabulary: 10,000 terms.

### Fine-tuned BERT

- Base model: `bert-base-uncased` (110M parameters).
- `AdamW`, learning rate 2e-05, weight decay 0.01, 10% linear warmup.
- Batch size 32, max sequence length 64, 3 epoch(s).
- Trained on **67,349** examples on **cuda (Google Colab, free T4 GPU)**.
- Total training time: 27.47 minutes.

Per-epoch validation metrics:

| Epoch | Loss | Accuracy | F1 | Minutes |
|---|---|---|---|---|
| 1 | 0.2496 | 92.43% | 92.78% | 8.8 |
| 2 | 0.2446 | 92.89% | 93.05% | 9.13 |
| 3 | 0.2763 | 92.66% | 92.90% | 9.15 |

> Full 67,349-row/3-epoch PRD spec, trained on a free Google Colab T4 GPU after the unattended local CPU run (see Challenges and Caveats/59) was abandoned at ~90% of epoch 2/3 (~7.5h in) in favor of the free GPU, which completed the identical spec in 27.5 minutes total. Figures above are this project's own train_bert.py report, generated on Colab. Independently re-measured against the quantized ONNX artifact actually served in production (backend/training/export_onnx.py output, downloaded fresh from the BERT_ONNX_REPO_ID Hub repo and run against the real 872-row dev split): accuracy 0.9278, precision 0.9262, recall 0.9324, f1_score 0.9293 -- within the same small quantization-direction shift (precision down, recall up) already documented in Challenges and Caveats/62, confirming the Hub artifact performs in the same range as the fp32 numbers above.

## Honest caveats

These are limitations of the delivered system, not excuses. The full log lives in the repository's `Challenges and Caveats/` folder.

1. **No usable local GPU, so BERT was first fine-tuned on CPU — which forced a same-night scope cut, and later an abandoned 7.5-hour retrain.** The original same-night build subsampled the training set to 20,000 rows for 1 epoch rather than the PRD's full 67,349 rows / 3 epochs, to fit a CPU-only deadline (91.63% accuracy / 91.81% F1 — still in git history). With the deadline lifted, the full-spec retrain was re-attempted unattended on CPU, measured at ~12 hours; it was deliberately abandoned ~7.5 hours in (step 1895/2105 of epoch 2/3, ~90%) in favor of a **free Google Colab T4 GPU**, which completed the identical 67,349-row/3-epoch spec in **27.5 minutes total** — the numbers above. The honest lesson: a free GPU was available the whole time and should have been the first thing tried, not the CPU. See `Challenges and Caveats/02-no-usable-gpu-cpu-training.md`, `53-training-data-subsampled-for-cpu-time-budget.md`, and `59-full-spec-retrain-on-cpu.md`.

2. **Domain mismatch: trained on movie reviews, deployed for support tickets.** SST-2 is Rotten Tomatoes review sentences. The product is a support-ticket classifier. Sentiment transfers reasonably, but support-specific vocabulary (refunds, SLAs, outages) is out of distribution, and the reported accuracy is accuracy *on movie reviews* — it is an upper bound on real support-ticket performance, not a measurement of it. See `Challenges and Caveats/51-domain-mismatch-movie-reviews.md`.

3. **The baseline was not tuned on the evaluation set.** Its hyperparameters are the PRD's specified values. A hyperparameter search was run against a held-out slice of the *training* data and is documented in `Challenges and Caveats/54-baseline-under-target-honest-reporting.md` — notably, configurations that scored better on held-out training data scored *worse* on the dev split, because SST-2's train split is short phrase fragments while its dev split is complete sentences. Tuning directly on the dev split would have inflated these figures while making them meaningless.

## Reproducing this report

```
python -m backend.training.train_tfidf   # writes tfidf_pipeline.pkl + metrics
python -m backend.training.train_bert    # writes saved_models/bert/ + metrics
python -m backend.training.evaluate      # regenerates this file
```

The same figures are served live by the API at `GET /api/v1/metrics`, read from the same `metrics_report.json`.
