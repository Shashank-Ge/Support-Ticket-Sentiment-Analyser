# Caveat 54 — The TF-IDF baseline lands below the PRD's 83% target, and tuning it honestly made it worse

**Severity:** Low (the baseline's job is to be beaten, and it is)
**Hit at:** Backend build, baseline training
**Status:** Accepted and reported as measured

## What happened

The PRD (section 11) sets these targets for the baseline:

| Metric | Target | Measured | Met? |
|---|---|---|---|
| Accuracy | >= 83% | **81.65%** | no |
| F1 score | >= 83% | **82.57%** | no |
| Precision | >= 82% | **79.96%** | no |
| Recall | >= 82% | **85.36%** | yes |

Three of the four targets were missed, by between 0.4 and 2 points. The figures
reported in `docs/evaluation_report.md` and at `GET /api/v1/metrics` are the
measured ones, not the targets.

## Why it happened

Two reasons, and the second is the interesting one.

**1. The targets were optimistic.** Published TF-IDF + Logistic Regression
baselines on SST-2 generally land in the 80–85% band. 83% is inside that band
but toward its top; 81.65% is an ordinary result for this model class on this
dataset, not a broken one. The confusion matrix shows a healthy, balanced
classifier with no degenerate behaviour:

```
                Negative   Positive
  actual Negative    333         95
  actual Positive     65        379
```

**2. SST-2's train and dev splits have different shapes, so honest tuning
pushes the dev score down.** A hyperparameter search was run over
`max_features`, `min_df` and the regularisation strength `C`, selecting on a
held-out 10% slice of the **training** data (never on the dev split). The
result was counter-intuitive:

| Config | Held-out train acc | Dev acc | Dev F1 |
|---|---|---|---|
| `min_df=2, C=1.0` (PRD spec, shipped) | 87.23% | **81.54%** | **82.52%** |
| `min_df=1, C=4.0` | 88.57% | 80.28% | 81.55% |
| `min_df=1, C=8.0` | **88.76%** | 80.50% | 81.80% |
| `min_df=2, C=4.0` | 88.60% | 80.39% | 81.63% |

Every configuration that scored *better* on held-out training data scored
*worse* on the dev split. The correlation is inverted.

The cause is in the dataset itself. SST-2's 67,349-row train split is largely
**short phrase fragments** harvested from the Stanford Sentiment Treebank's
parse trees — rows like `"hide new secretions from the parental units"` or bare
two-word phrases. The 872-row dev split is **complete sentences**. So a weaker
regularisation that lets the model memorise fragment-level vocabulary fits the
training distribution better while generalising *worse* to full sentences.

## How it was resolved

**Kept the PRD's specified configuration and reported the measured numbers.**

The alternative was to pick `C` by its dev-split score. That would have bought
roughly a point of accuracy and destroyed the number's meaning: the dev split is
the only held-out data available (GLUE withholds the test labels — see caveat
52), so tuning on it would make every reported figure a training score wearing
an evaluation label. A 82.5% that is honestly held out is worth more than an
83.5% that is not.

No change was made to chase the target. The miss is reported in the generated
evaluation report, marked **not met** per metric, rather than omitted.

## What I learned

1. **A target you cannot hit honestly is information, not a failure.** The
   baseline exists to give BERT something real to beat, and it does that whether
   it scores 81% or 83%. Quietly tuning on the eval set to hit a number in a
   planning document would have been the actual failure.
2. **"Validation accuracy went up" is not the same as "the model got better."**
   It depends entirely on whether the validation data looks like the data you
   will be scored on. Here it provably did not, and the held-out score was an
   actively misleading guide.
3. **Know what is inside your dataset, not just its row count.** The train/dev
   shape difference in SST-2 is not mentioned in the PRD and is not visible from
   `len(dataset)`. It only showed up from printing actual rows — and it explains
   the whole result.
4. **Report the number you measured.** Three missed targets stated plainly are
   more credible than four met ones that cannot be reproduced.
