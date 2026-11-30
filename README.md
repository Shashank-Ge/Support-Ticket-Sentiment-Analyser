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

For real measured accuracy/F1 numbers, see [`PROJECT/docs/evaluation_report.md`](PROJECT/docs/evaluation_report.md)
(generated from an actual evaluation run, not hand-typed) or hit the live `/api/v1/metrics` endpoint.

## Why two separate folders at the root

This was built end-to-end in a single overnight session as a solo project. Keeping
the PRD, the honest build log, and the actual code in visibly separate places was
a deliberate choice — it makes it easy to show *what was asked for*, *what actually
happened while building it*, and *what was delivered*, as three distinct things
during a presentation.
