# Evaluation Report: Fine-tuned BERT vs. TF-IDF Baseline

**Project:** Support-Ticket Sentiment Classifier  
**Generated:** 2026-12-01 00:02 by `backend/training/evaluate.py`  
**Evaluation set:** GLUE SST-2 validation split, 872 examples  
**Task:** binary sentiment classification (Negative = 0, Positive = 1)

> This file is generated. Do not edit it by hand -- change the training scripts and re-run `python -m backend.training.evaluate`.

> **BERT results pending.** Fine-tuning had not finished when this report was generated, so the BERT column below is incomplete. Re-run `python -m backend.training.evaluate` once `backend/training/train_bert.py` has written its metrics.

## Results

| Metric | TF-IDF + LogReg (baseline) | Fine-tuned BERT | Improvement |
|---|---|---|---|
| Accuracy | 81.65% | _pending_ | _pending_ |
| F1 score | 82.57% | _pending_ | _pending_ |
| Precision | 79.96% | _pending_ | _pending_ |
| Recall | 85.36% | _pending_ | _pending_ |

Improvement is in **percentage points** (BERT minus baseline), not relative change.

## Against the PRD's success criteria

| Metric | Baseline (measured / target) | BERT (measured / target) |
|---|---|---|
| Accuracy | 81.65% — target >= 83% (**not met**) | _pending_ — target >= 90% (pending) |
| F1 score | 82.57% — target >= 83% (**not met**) | _pending_ — target >= 90% (pending) |
| Precision | 79.96% — target >= 82% (**not met**) | _pending_ — target >= 89% (pending) |
| Recall | 85.36% — target >= 82% (met) | _pending_ — target >= 89% (pending) |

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

## Honest caveats

These are limitations of the delivered system, not excuses. The full log lives in the repository's `Challenges and Caveats/` folder.

1. **No usable GPU — BERT was fine-tuned on CPU.** This forced two deviations from the PRD's training config: a stratified subsample of the training set rather than all 67,349 rows, and fewer epochs than specified. Class balance was preserved exactly in the subsample. With a GPU and the full set, BERT's numbers above would be expected to improve, not degrade. See `Challenges and Caveats/02-no-usable-gpu-cpu-training.md` and `53-training-data-subsampled-for-cpu-time-budget.md`.

2. **Domain mismatch: trained on movie reviews, deployed for support tickets.** SST-2 is Rotten Tomatoes review sentences. The product is a support-ticket classifier. Sentiment transfers reasonably, but support-specific vocabulary (refunds, SLAs, outages) is out of distribution, and the reported accuracy is accuracy *on movie reviews* — it is an upper bound on real support-ticket performance, not a measurement of it. See `Challenges and Caveats/51-domain-mismatch-movie-reviews.md`.

3. **The baseline was not tuned on the evaluation set.** Its hyperparameters are the PRD's specified values. A hyperparameter search was run against a held-out slice of the *training* data and is documented in `Challenges and Caveats/54-baseline-under-target-honest-reporting.md` — notably, configurations that scored better on held-out training data scored *worse* on the dev split, because SST-2's train split is short phrase fragments while its dev split is complete sentences. Tuning directly on the dev split would have inflated these figures while making them meaningless.

## Reproducing this report

```
python -m backend.training.train_tfidf   # writes tfidf_pipeline.pkl + metrics
python -m backend.training.train_bert    # writes saved_models/bert/ + metrics
python -m backend.training.evaluate      # regenerates this file
```

The same figures are served live by the API at `GET /api/v1/metrics`, read from the same `metrics_report.json`.
