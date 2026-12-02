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
| Accuracy | 81.65% | **92.66%** | BERT yes · TF-IDF no |
| F1 score | 82.57% | **92.90%** | BERT yes · TF-IDF no |
| Precision | 79.96% | **91.48%** | BERT yes · TF-IDF no |
| Recall | 85.36% | **94.37%** | both yes |

BERT beats the TF-IDF baseline by **+11.01 points accuracy** and **+10.33 points F1** —
the PRD's critical requirement — now trained on the PRD's exact spec: the full
67,349-row training set for 3 epochs. The same-night build originally shipped a
stratified 20,000-row/1-epoch subsample to fit a CPU-only deadline (91.63%
accuracy / 91.81% F1 — still in git history, see
[`Challenges and Caveats/53`](Challenges%20and%20Caveats/53-training-data-subsampled-for-cpu-time-budget.md)).
The full-spec retrain was first re-attempted unattended on CPU (measured at ~12
hours) and deliberately abandoned ~7.5 hours in, ~90% through epoch 2 of 3, in
favor of a **free Google Colab T4 GPU**, which finished the identical spec in
**27.5 minutes total** — the numbers above come from that run. See
[`Challenges and Caveats/59`](Challenges%20and%20Caveats/59-full-spec-retrain-on-cpu.md)
for the honest writeup of that pivot. Both numbers are generated, not hand-typed — see
[`PROJECT/docs/evaluation_report.md`](PROJECT/docs/evaluation_report.md) or the live
`GET /api/v1/metrics` endpoint.

## Why two separate folders at the root

This was built end-to-end in a single overnight session as a solo project. Keeping
the PRD, the honest build log, and the actual code in visibly separate places was
a deliberate choice — it makes it easy to show *what was asked for*, *what actually
happened while building it*, and *what was delivered*, as three distinct things
during a presentation.
