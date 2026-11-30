"""SST-2 dataset loading utilities.

This is the ONLY place in the project that knows where the data comes from.
Both training scripts (TF-IDF and BERT) and the evaluation script import from here.

Why that matters: the PRD's original dataset name, "glue", is dead. Because the
name lives in exactly one file, fixing it was a one-line change instead of a hunt.
See: Challenges and Caveats/01-glue-dataset-shorthand-broken.md
"""

from __future__ import annotations

from datasets import load_dataset

# ---------------------------------------------------------------------------
# Constants -- every magic value in this project's data layer, in one place.
# ---------------------------------------------------------------------------

# Fully-qualified Hugging Face repo id. NOT just "glue": that shorthand was
# removed when the Hub dropped script-based datasets. "nyu-mll" is the NYU
# Machine Learning for Language lab, who created the GLUE benchmark.
DATASET_REPO = "nyu-mll/glue"

# Which of GLUE's nine tasks we want.
DATASET_CONFIG = "sst2"

# Maps a numeric model output to a human-readable word.
# This ordering is defined by the dataset -- ClassLabel(names=['negative',
# 'positive']) -- and must never be guessed.
LABEL_NAMES = ["Negative", "Positive"]

# The split every metric in this project is reported on. GLUE's `test` split
# has all labels set to -1 ("withheld"), so it cannot be scored locally.
# See: Challenges and Caveats/52-test-split-is-unlabelled.md
EVAL_SPLIT = "validation"

_cache = None


def load_sst2():
    """Load SST-2, downloading on first call and serving from cache afterwards.

    Returns:
        DatasetDict with keys "train", "validation", "test".
    """
    global _cache
    if _cache is None:
        _cache = load_dataset(DATASET_REPO, DATASET_CONFIG)
    return _cache


def get_split_texts_and_labels(split: str) -> tuple[list[str], list[int]]:
    """Return one split as two plain Python lists: (texts, labels).

    scikit-learn has no concept of a Hugging Face Dataset, so the TF-IDF
    pipeline needs plain lists. BERT uses the Dataset object directly.
    """
    data = load_sst2()[split]
    # list(...) matters here: indexing a HF Dataset by column name returns a
    # lazy Column-like object, not a plain Python list. It behaves like a
    # list for len()/indexing/printing, which is why this bug slipped past
    # manual testing -- but transformers 5.x's tokenizer does a strict
    # isinstance(x, list) check and rejects it outright.
    # See: Challenges and Caveats/03-lazy-column-vs-list-type-mismatch.md
    return list(data["sentence"]), list(data["label"])


def get_train_texts_and_labels() -> tuple[list[str], list[int]]:
    """The 67,349-row training split."""
    return get_split_texts_and_labels("train")


def get_validation_texts_and_labels() -> tuple[list[str], list[int]]:
    """The 872-row validation (a.k.a. "dev") split -- our evaluation set."""
    return get_split_texts_and_labels(EVAL_SPLIT)


def label_to_name(label_id: int) -> str:
    """Convert a numeric prediction (0 or 1) into "Negative" or "Positive".

    Lives here so the mapping exists in exactly ONE place: the API returns both
    forms ("label": "Negative", "label_id": 0) and if they ever disagree the
    bug is invisible and miserable to track down.
    """
    return LABEL_NAMES[label_id]


def dataset_stats() -> dict:
    """Summary statistics, used by the data-exploration notebook and the README."""
    ds = load_sst2()
    stats = {}
    for name, split in ds.items():
        labels = split["label"]
        counts: dict[int, int] = {}
        for value in labels:
            counts[value] = counts.get(value, 0) + 1
        word_counts = [len(sentence.split()) for sentence in split["sentence"]]
        stats[name] = {
            "rows": len(split),
            "label_counts": dict(sorted(counts.items())),
            "words_min": min(word_counts),
            "words_max": max(word_counts),
            "words_mean": round(sum(word_counts) / len(word_counts), 2),
        }
    return stats


if __name__ == "__main__":
    import json

    ds = load_sst2()
    print("splits:", {name: len(split) for name, split in ds.items()})

    train_texts, train_labels = get_train_texts_and_labels()
    val_texts, val_labels = get_validation_texts_and_labels()
    print(f"train: {len(train_texts)} texts, {len(train_labels)} labels")
    print(f"val:   {len(val_texts)} texts, {len(val_labels)} labels")
    print(f"first train row: {train_texts[0]!r} -> {label_to_name(train_labels[0])}")
    print(f"first val row:   {val_texts[0]!r} -> {label_to_name(val_labels[0])}")
    print("\nstats:", json.dumps(dataset_stats(), indent=2))
