# Challenge 03 — A lazy "Column" object silently isn't a list, and BERT training crashed on it

**Severity:** Medium (crashed the training run ~1 minute in; caught immediately via log monitoring)
**Hit at:** Hour 2, first BERT training launch
**Status:** Resolved

## What happened

`backend/training/train_bert.py` crashed while building the validation dataset,
a few seconds after it had already successfully built the training dataset
from the *same* data_loader function:

```
ValueError: text input must be of type `str` (single example), `list[str]`
(batch or single pretokenized example) or `list[list[str]]` ...
```

## Why it happened

`data_loader.get_split_texts_and_labels()` returned `data["sentence"]` directly
-- indexing a Hugging Face `Dataset` by column name. In `datasets` 5.x this
returns a lazy column-like object, not a plain Python `list`. It supports
`len()`, indexing, and iteration, so it *looks* like a list in casual testing
(the module's own self-test, run earlier, printed its contents fine) -- but
`isinstance(x, list)` is `False`.

`transformers` 5.x's tokenizer does exactly that strict type check and rejects
anything that isn't a true `list`.

The reason the training split did not hit this and the validation split did:
`train_bert.py`'s `stratified_subsample()` rebuilds the training texts via a
list comprehension (`[texts[i] for i in picked_indices]`), which produces a
genuine `list` as a side effect. The validation texts pass straight through
with no such transformation, so the underlying type mismatch stayed hidden
until the exact line that needed a real list.

## How it was resolved

Fixed at the source, in `data_loader.py`:

```python
return list(data["sentence"]), list(data["label"])
```

One line, one place -- exactly the point of keeping all dataset access behind
a single module (see `feat(data)` commit). Every caller is fixed at once.

## What I learned

1. **"Looks like a list" and "is a list" are different claims, and only one of
   them is checked by strict library code.** Duck-typing works until a library
   does an explicit `isinstance` check, and that failure mode gives no warning
   until it happens.
2. **An accidental workaround can hide a real bug.** The list comprehension in
   `stratified_subsample` fixed the type for training data by coincidence, not
   by design -- which meant the bug was still live and would have resurfaced
   the moment validation data (or any other untransformed column) was used
   directly.
3. **Background-process monitoring paid for itself immediately.** A log
   monitor armed on the training process caught this crash within seconds of
   it happening, rather than it being discovered an hour later when checking
   on "finished" training that had actually died at minute one.
