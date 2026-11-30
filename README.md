# Support-Ticket Sentiment Classifier

A full-stack AI application that fine-tunes **BERT** to classify customer support
tickets and reviews as **Positive** or **Negative**, benchmarked against a
**TF-IDF + Logistic Regression** baseline on the GLUE SST-2 dataset.

This repository is split into three parts:

| Folder | What's in it |
|---|---|
| **[`PROJECT/`](PROJECT/)** | All source code: FastAPI backend, React frontend, training scripts, notebooks, and docs. **Start here to run the app** — see [`PROJECT/README.md`](PROJECT/README.md) for setup and usage. |
| **[`Challenges and Caveats/`](Challenges%20and%20Caveats/)** | A running log of real problems hit while building this (with root cause and fix) and honest limitations of the delivered system. Written for the presentation, not polished after the fact. |
| **`Support Ticket Sentiment Analyzer PRD.pdf`** | The original product requirements document this project implements. |

## At a glance

- **Primary model:** `bert-base-uncased` fine-tuned on SST-2 (GLUE benchmark)
- **Baseline:** TF-IDF (unigrams + bigrams) + Logistic Regression
- **Backend:** FastAPI, serving both models behind one REST API
- **Frontend:** React 18 + Vite + Tailwind CSS + Recharts, dark-theme analytics dashboard
- **Dataset:** [SST-2](https://huggingface.co/datasets/nyu-mll/glue) — 67,349 train / 872 validation / 1,821 (unlabeled) test rows

### Measured results (GLUE SST-2 dev split, 872 examples)

| Metric | TF-IDF baseline | Fine-tuned BERT | PRD target met? |
|---|---|---|---|
| Accuracy | 81.65% | **91.63%** | BERT yes · TF-IDF no |
| F1 score | 82.57% | **91.81%** | BERT yes · TF-IDF no |
| Precision | 79.96% | **91.50%** | BERT yes · TF-IDF no |
| Recall | 85.36% | **92.12%** | both yes |

BERT beats the TF-IDF baseline by **+9.98 points accuracy** and **+9.24 points F1** — the
PRD's critical requirement — despite being fine-tuned on a stratified 20,000-row
subsample for 1 epoch rather than the full 67,349 rows for 3 epochs (a deliberate,
documented scope cut to fit a same-night CPU-only build; see
[`Challenges and Caveats/53`](Challenges%20and%20Caveats/53-training-data-subsampled-for-cpu-time-budget.md)).
Both numbers are generated, not hand-typed — see
[`PROJECT/docs/evaluation_report.md`](PROJECT/docs/evaluation_report.md) or the live
`GET /api/v1/metrics` endpoint.

## Why two separate folders at the root

This was built end-to-end in a single overnight session as a solo project. Keeping
the PRD, the honest build log, and the actual code in visibly separate places was
a deliberate choice — it makes it easy to show *what was asked for*, *what actually
happened while building it*, and *what was delivered*, as three distinct things
during a presentation.
