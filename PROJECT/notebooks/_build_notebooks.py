"""Generator for this project's Jupyter notebooks.

Why a generator script instead of hand-editing .ipynb JSON: notebook files are
JSON documents with cell outputs, execution counts, and metadata baked in.
Writing them by hand is error-prone (one bad comma breaks the whole file) and
makes diffs unreadable. This script defines each notebook's cells as plain
Python data, builds the .ipynb with nbformat, and executes it with nbclient
so every output shown in the notebook is REAL, not typed-in-by-hand fiction.

Run with:  ..\.venv\Scripts\python.exe notebooks\_build_notebooks.py
"""

import sys
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
NOTEBOOKS_DIR = PROJECT_ROOT / "notebooks"


def make_notebook(cells):
    nb = nbf.v4.new_notebook()
    nb["cells"] = cells
    nb["metadata"] = {
        "kernelspec": {
            "display_name": "Python 3 (sentiment-analyser venv)",
            "language": "python",
            "name": "python3",
        },
        "language_info": {"name": "python", "version": "3.13"},
    }
    return nb


def md(text):
    return nbf.v4.new_markdown_cell(text)


def code(text):
    return nbf.v4.new_code_cell(text)


def build_and_run(name, cells):
    nb = make_notebook(cells)
    path = NOTEBOOKS_DIR / name
    # The kernel's working directory must be NOTEBOOKS_DIR, not PROJECT_ROOT:
    # every cell below uses paths like '../docs/...' and 'sys.path.insert(0,
    # "..")' written as if the notebook were opened and run from inside
    # notebooks/ (the normal way a person runs it). Setting this to
    # PROJECT_ROOT made '..' resolve one level too high and crashed the first
    # run on a FileNotFoundError when saving a plot.
    client = NotebookClient(
        nb,
        timeout=900,
        kernel_name="python3",
        resources={"metadata": {"path": str(NOTEBOOKS_DIR)}},
    )
    print(f"Executing {name} ...")
    client.execute()
    nbf.write(nb, path)
    print(f"Wrote {path}")


# ===========================================================================
# 01_data_exploration.ipynb
# ===========================================================================
nb01_cells = [
    md(
        "# 01 — SST-2 Data Exploration\n\n"
        "**Support-Ticket Sentiment Classifier** — exploratory analysis of the "
        "training data before building any model.\n\n"
        "This notebook answers: what does the data actually look like, how is it "
        "split, how balanced are the labels, and how long are the sentences? "
        "Every output below is real — this notebook is executed, not hand-typed."
    ),
    code(
        "import sys\n"
        "sys.path.insert(0, '..')\n"
        "from backend.data.data_loader import load_sst2, dataset_stats, LABEL_NAMES\n"
        "import json\n\n"
        "ds = load_sst2()\n"
        "print('Splits and row counts:')\n"
        "for name, split in ds.items():\n"
        "    print(f'  {name:12} {len(split):>6} rows   columns={split.column_names}')"
    ),
    md(
        "## Why `nyu-mll/glue` and not `glue`\n\n"
        "The PRD's own sample code (`load_dataset(\"glue\", \"sst2\")`) no longer "
        "works — Hugging Face removed bare-name shortcuts for script-based "
        "datasets. The fully-qualified repo id `nyu-mll/glue` (NYU's Machine "
        "Learning for Language lab, who built the GLUE benchmark) is the fix, "
        "and it's the only thing `data_loader.py` hardcodes. See "
        "`Challenges and Caveats/01-glue-dataset-shorthand-broken.md` for the "
        "full writeup."
    ),
    md("## Sample rows from each split"),
    code(
        "for split_name in ['train', 'validation', 'test']:\n"
        "    print(f'--- {split_name} ---')\n"
        "    for row in ds[split_name].select(range(3)):\n"
        "        label_str = LABEL_NAMES[row['label']] if row['label'] in (0, 1) else 'WITHHELD (-1)'\n"
        "        print(f\"  [{label_str:16}] {row['sentence'][:70]!r}\")\n"
        "    print()"
    ),
    md(
        "Notice the `test` split: every label prints as **WITHHELD (-1)**. GLUE "
        "deliberately hides test labels to prevent leaderboard overfitting "
        "(you submit predictions to their server to be scored). This project "
        "therefore evaluates everything on the 872-row **validation** split "
        "instead — see `Challenges and Caveats/52-test-split-is-unlabelled.md`."
    ),
    md("## Label balance across splits"),
    code(
        "stats = dataset_stats()\n"
        "print(json.dumps(stats, indent=2))"
    ),
    code(
        "import matplotlib.pyplot as plt\n\n"
        "fig, axes = plt.subplots(1, 2, figsize=(11, 4))\n\n"
        "for ax, split_name in zip(axes, ['train', 'validation']):\n"
        "    counts = stats[split_name]['label_counts']\n"
        "    labels = [LABEL_NAMES[int(k)] for k in counts.keys()]\n"
        "    values = list(counts.values())\n"
        "    colors = ['#EF4444' if l == 'Negative' else '#10B981' for l in labels]\n"
        "    ax.bar(labels, values, color=colors)\n"
        "    ax.set_title(f'{split_name} label balance (n={sum(values)})')\n"
        "    for i, v in enumerate(values):\n"
        "        ax.text(i, v + max(values)*0.01, str(v), ha='center')\n\n"
        "plt.tight_layout()\n"
        "plt.savefig('../docs/label_balance.png', dpi=110)\n"
        "plt.show()"
    ),
    md(
        "## Sentence length\n\n"
        "This matters directly for training speed: BERT's cost scales with "
        "sequence length, and the PRD's suggested `max_length=128` turns out "
        "to be mostly wasted padding for this dataset (see the printed mean "
        "below vs. 128)."
    ),
    code(
        "train_lens = [len(s.split()) for s in ds['train']['sentence']]\n"
        "plt.figure(figsize=(8, 4))\n"
        "plt.hist(train_lens, bins=40, color='#4F46E5', edgecolor='white', linewidth=0.3)\n"
        "plt.axvline(sum(train_lens)/len(train_lens), color='#EF4444', linestyle='--',\n"
        "            label=f'mean = {sum(train_lens)/len(train_lens):.1f} words')\n"
        "plt.axvline(128, color='#94A3B8', linestyle=':', label='PRD suggested max_length (128 tokens)')\n"
        "plt.xlabel('sentence length (words)')\n"
        "plt.ylabel('count')\n"
        "plt.title('SST-2 train sentence lengths')\n"
        "plt.legend()\n"
        "plt.tight_layout()\n"
        "plt.savefig('../docs/sentence_lengths.png', dpi=110)\n"
        "plt.show()\n\n"
        "print(f'min={min(train_lens)} max={max(train_lens)} mean={sum(train_lens)/len(train_lens):.1f}')\n"
        "print(f'A fixed max_length=128 would pad the average sentence with '\n"
        "      f'{128 - sum(train_lens)/len(train_lens):.0f} empty tokens (~{100*(1-sum(train_lens)/len(train_lens)/128):.0f}% waste).')"
    ),
    md(
        "## Takeaways carried into modeling\n\n"
        "1. **Train on `train`, evaluate on `validation`, never touch `test`.**\n"
        "2. **Label balance is close to even** (~44% negative / 56% positive) "
        "so accuracy is a meaningful metric here (a constant-prediction "
        "baseline would only score ~56%, which is the floor any real model "
        "must clear).\n"
        "3. **Sentences are short.** Mean length is nowhere near the PRD's "
        "suggested 128-token cap — the training script uses dynamic padding "
        "and a 64-token cap instead, for a large CPU speedup with no accuracy "
        "cost. See `backend/training/train_bert.py` and "
        "`Challenges and Caveats/02-no-usable-gpu-cpu-training.md`."
    ),
]

# ===========================================================================
# 02_tfidf_baseline.ipynb
# ===========================================================================
nb02_cells = [
    md(
        "# 02 — TF-IDF Baseline\n\n"
        "The classical NLP baseline BERT has to beat. This notebook walks "
        "through the same pipeline used in `backend/training/train_tfidf.py` "
        "at a smaller, readable scale, then loads the real saved pipeline's "
        "measured metrics for comparison.\n\n"
        "**Why bother with a baseline at all?** Because \"BERT gets 92% "
        "accuracy\" means nothing on its own -- 92% could be impressive or "
        "mediocre depending on how hard the task is. A baseline gives that "
        "number context: TF-IDF is a strong, fast, well-understood method, "
        "so the gap between it and BERT is a fair measure of what the extra "
        "complexity (and extra training time) actually buys."
    ),
    code(
        "import sys\n"
        "sys.path.insert(0, '..')\n"
        "from backend.data.data_loader import get_train_texts_and_labels, get_validation_texts_and_labels\n"
        "from sklearn.feature_extraction.text import TfidfVectorizer\n"
        "from sklearn.linear_model import LogisticRegression\n"
        "from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score\n\n"
        "train_texts, train_labels = get_train_texts_and_labels()\n"
        "val_texts, val_labels = get_validation_texts_and_labels()\n"
        "print(f'{len(train_texts)} train rows, {len(val_texts)} validation rows')"
    ),
    md(
        "## How TF-IDF represents text\n\n"
        "**TF** (term frequency): how often a word appears in this sentence.\n"
        "**IDF** (inverse document frequency): words that appear in almost "
        "every sentence (\"the\", \"a\") get a LOW weight; words that are rare "
        "across the dataset but present here get a HIGH weight -- because "
        "rare, specific words carry more information about what makes this "
        "sentence distinctive.\n\n"
        "`ngram_range=(1,2)` means it counts single words AND consecutive "
        "word pairs (\"not good\" is a very different signal from \"not\" and "
        "\"good\" counted separately)."
    ),
    code(
        "vectorizer = TfidfVectorizer(max_features=10_000, ngram_range=(1, 2), lowercase=True)\n"
        "X_train = vectorizer.fit_transform(train_texts)\n"
        "X_val = vectorizer.transform(val_texts)\n"
        "print(f'vocabulary size: {len(vectorizer.vocabulary_)}')\n"
        "print(f'X_train shape: {X_train.shape}  (rows, features)')\n\n"
        "example_idx = 2\n"
        "row = X_train[example_idx]\n"
        "top_terms = sorted(zip(row.indices, row.data), key=lambda x: -x[1])[:6]\n"
        "feature_names = vectorizer.get_feature_names_out()\n"
        "print(f\"\\nsentence: {train_texts[example_idx]!r}\")\n"
        "print('highest-weighted terms:', [(feature_names[i], round(w, 3)) for i, w in top_terms])"
    ),
    code(
        "clf = LogisticRegression(max_iter=1000)\n"
        "clf.fit(X_train, train_labels)\n\n"
        "val_preds = clf.predict(X_val)\n"
        "acc = accuracy_score(val_labels, val_preds)\n"
        "f1 = f1_score(val_labels, val_preds)\n"
        "prec = precision_score(val_labels, val_preds)\n"
        "rec = recall_score(val_labels, val_preds)\n\n"
        "print(f'accuracy:  {acc:.4f}')\n"
        "print(f'f1_score:  {f1:.4f}')\n"
        "print(f'precision: {prec:.4f}')\n"
        "print(f'recall:    {rec:.4f}')\n"
        "print('\\n(This mirrors backend/training/train_tfidf.py, which trains on the')\n"
        "print('full dataset and saves the production pipeline to saved_models/tfidf_pipeline.pkl)')"
    ),
    md(
        "## Where TF-IDF struggles\n\n"
        "It has no concept of word order beyond adjacent pairs, and no "
        "concept of meaning -- it cannot tell that \"not good\" and \"bad\" are "
        "related ideas unless it happened to see \"not good\" often enough in "
        "training. This is exactly the gap BERT is built to close: it "
        "represents each word in the context of the whole sentence, not as "
        "an isolated count."
    ),
]


# ===========================================================================
# 03_bert_finetuning.ipynb
# ===========================================================================
nb03_cells = [
    md(
        "# 03 — BERT Fine-Tuning\n\n"
        "Full training is a long-running process (~1 hour on this machine's "
        "CPU for 1 epoch over a 20,000-row stratified subsample -- see "
        "`Challenges and Caveats/02` and `/53` for why) and runs as the "
        "standalone script `backend/training/train_bert.py`, not inside this "
        "notebook. Re-running the whole fine-tune here would mean paying that "
        "cost twice for no benefit.\n\n"
        "This notebook instead demonstrates the key mechanics -- tokenization, "
        "model architecture, what fine-tuning actually changes -- at a scale "
        "that runs in seconds, then loads the **real** metrics produced by "
        "the actual training run."
    ),
    code(
        "import sys\n"
        "sys.path.insert(0, '..')\n"
        "import torch\n"
        "from transformers import AutoTokenizer, AutoModelForSequenceClassification\n\n"
        "tokenizer = AutoTokenizer.from_pretrained('bert-base-uncased')\n"
        "sample = \"Your app keeps crashing and I've lost my data twice!\"\n"
        "encoded = tokenizer(sample, return_tensors='pt')\n"
        "tokens = tokenizer.convert_ids_to_tokens(encoded['input_ids'][0])\n"
        "print('input text:', sample)\n"
        "print('tokens:    ', tokens)\n"
        "print('input_ids: ', encoded['input_ids'][0].tolist())"
    ),
    md(
        "Notice `[CLS]` at the start and `[SEP]` at the end -- special tokens "
        "BERT was pretrained to use. `[CLS]`'s final hidden state is what the "
        "classification head reads to make its prediction; it's trained to "
        "accumulate a summary of the whole sentence precisely because every "
        "pretraining example asked it to."
    ),
    code(
        "model = AutoModelForSequenceClassification.from_pretrained('bert-base-uncased', num_labels=2)\n"
        "n_params = sum(p.numel() for p in model.parameters())\n"
        "n_trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)\n"
        "print(f'total parameters:     {n_params/1e6:.1f}M')\n"
        "print(f'trainable parameters: {n_trainable/1e6:.1f}M  (all of them -- full fine-tuning, not a frozen backbone)')\n\n"
        "classifier_head = model.classifier\n"
        "print(f'\\nthe only NEW layer vs. pretrained BERT: {classifier_head}')\n"
        "print('(768 hidden units -> 2 classes. Everything below this layer started from')\n"
        "print('Google\\'s pretrained weights; fine-tuning adjusts ALL of it on SST-2, not just this head.)')"
    ),
    code(
        "with torch.no_grad():\n"
        "    out = model(**encoded)\n"
        "probs = torch.softmax(out.logits, dim=-1)[0]\n"
        "print(f'logits (untrained classifier head, meaningless yet): {out.logits[0].tolist()}')\n"
        "print(f'softmax probabilities: Negative={probs[0]:.3f}  Positive={probs[1]:.3f}')\n"
        "print(\"\\nThis is what every prediction looked like before training started --\")\n"
        "print('close to 50/50, because the classification head above was just randomly initialized.')"
    ),
    md("## Real results from the actual training run"),
    code(
        "import json\n"
        "from pathlib import Path\n\n"
        "metrics_path = Path('../backend/saved_models/metrics_report.json')\n"
        "if metrics_path.exists():\n"
        "    report = json.loads(metrics_path.read_text())\n"
        "    if 'bert' in report:\n"
        "        print(json.dumps(report['bert'], indent=2))\n"
        "    else:\n"
        "        print('BERT training was still in progress when this notebook was last run.')\n"
        "else:\n"
        "    print('metrics_report.json not found yet -- BERT training had not saved results yet.')"
    ),
]


# ===========================================================================
# 04_evaluation_report.ipynb
# ===========================================================================
nb04_cells = [
    md(
        "# 04 — Evaluation Report: BERT vs. TF-IDF\n\n"
        "Final head-to-head comparison, read directly from "
        "`backend/saved_models/metrics_report.json` -- the same file the "
        "FastAPI `/api/v1/metrics` endpoint and the React `/report` page "
        "serve from. One source of truth, three different views of it."
    ),
    code(
        "import sys, json\n"
        "sys.path.insert(0, '..')\n"
        "from pathlib import Path\n"
        "import matplotlib.pyplot as plt\n"
        "import numpy as np\n\n"
        "report = json.loads(Path('../backend/saved_models/metrics_report.json').read_text())\n"
        "print(json.dumps(report, indent=2)[:2000])"
    ),
    code(
        "models_present = [m for m in ('bert', 'tfidf_baseline') if m in report]\n"
        "metrics = ['accuracy', 'precision', 'recall', 'f1_score']\n"
        "labels = {'bert': 'BERT (fine-tuned)', 'tfidf_baseline': 'TF-IDF + LogReg'}\n"
        "colors = {'bert': '#10B981', 'tfidf_baseline': '#4F46E5'}\n\n"
        "x = np.arange(len(metrics))\n"
        "width = 0.35\n"
        "fig, ax = plt.subplots(figsize=(9, 5))\n"
        "for i, m in enumerate(models_present):\n"
        "    values = [report[m][metric] for metric in metrics]\n"
        "    ax.bar(x + i*width - width/2, values, width, label=labels[m], color=colors[m])\n"
        "    for xi, v in zip(x + i*width - width/2, values):\n"
        "        ax.text(xi, v + 0.01, f'{v:.3f}', ha='center', fontsize=9)\n\n"
        "ax.set_xticks(x)\n"
        "ax.set_xticklabels([m.replace('_', ' ').title() for m in metrics])\n"
        "ax.set_ylim(0, 1.05)\n"
        "ax.set_title('BERT vs TF-IDF -- GLUE SST-2 dev split')\n"
        "ax.legend()\n"
        "plt.tight_layout()\n"
        "plt.savefig('../docs/bert_vs_tfidf.png', dpi=110)\n"
        "plt.show()"
    ),
    md(
        "## Methodology\n\n"
        "Both models are evaluated on the same 872-row GLUE SST-2 validation "
        "(\"dev\") split -- never on the `test` split, whose labels are "
        "withheld by GLUE (see `Challenges and Caveats/52`).\n\n"
        "- **TF-IDF baseline:** trained on the full 67,349-row training set. "
        "TfidfVectorizer (max 10,000 features, unigrams+bigrams) feeding a "
        "Logistic Regression classifier.\n"
        "- **BERT:** `bert-base-uncased` fine-tuned on a stratified 20,000-row "
        "subsample (1 epoch), a deliberate scope reduction from the PRD's "
        "full-dataset 3-epoch spec made under a same-night time budget with "
        "no usable local GPU -- see `Challenges and Caveats/02` and `/53` for "
        "the full reasoning and the benchmark numbers behind the decision.\n\n"
        "The PRD's critical requirement -- BERT must outperform the TF-IDF "
        "baseline on both accuracy and F1 -- is checked directly above: "
        "whichever bars are taller for BERT is the real, measured answer, "
        "not an assumed one."
    ),
]


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    if target in ("01", "all"):
        build_and_run("01_data_exploration.ipynb", nb01_cells)
    if target in ("02", "all"):
        build_and_run("02_tfidf_baseline.ipynb", nb02_cells)
    if target in ("03", "all"):
        build_and_run("03_bert_finetuning.ipynb", nb03_cells)
    if target in ("04", "all"):
        build_and_run("04_evaluation_report.ipynb", nb04_cells)
