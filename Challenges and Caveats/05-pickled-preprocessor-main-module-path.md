# Challenge 05 — The saved TF-IDF model only loaded from the script that made it

**Severity:** High (the trained baseline was unusable from the API)
**Hit at:** Backend build, first smoke test of the model wrapper
**Status:** Resolved

## What happened

`train_tfidf.py` trained the baseline, scored 81.65% on the dev split, saved
`tfidf_pipeline.pkl`, and its own self-test reloaded that file and predicted
correctly. Everything looked finished.

Then the API's model wrapper tried to load the exact same file and died:

```
AttributeError: Can't get attribute 'normalize_text' on
<module 'backend.models.tfidf_baseline' from '...backend/models/tfidf_baseline.py'>
```

The artifact loaded perfectly from one entrypoint and was broken from every
other one — including the API, the test suite, and the evaluation script.

## Why it happened

The vectorizer was built with a custom preprocessor:

```python
TfidfVectorizer(preprocessor=normalize_text, ...)
```

**Pickle does not serialize a function's code. It serializes the function's
qualified name and re-imports it on load.** So the `.pkl` did not contain the
normalisation logic — it contained the string `"__main__.normalize_text"`.

Why `__main__`? Because the training script is launched as
`python -m backend.training.train_tfidf`, which makes that module's `__name__`
equal to `"__main__"`. At save time, pickle recorded the preprocessor as living
in `__main__`.

That path is not a fixed location — it means "whatever module was the
entrypoint". Loading from the training script again happens to work, because
`__main__` is still `train_tfidf`. Loading from anywhere else makes pickle look
for `normalize_text` inside *that* process's entrypoint module, which does not
define it.

This is the nastiest shape a bug can take: the self-test that was written
specifically to prove the artifact round-trips **passed**, because it ran inside
the one process where the broken reference resolved.

## How it was resolved

Moved `normalize_text` into a new module, `backend/preprocessing.py`, that is
only ever *imported* and never run as `__main__`. Both the training script and
the serving wrapper now import it from there, so pickle records the stable path
`backend.preprocessing.normalize_text`, which resolves identically from every
entrypoint.

Retrained (20 seconds) and verified the artifact now loads from a different
entrypoint than the one that wrote it:

```
$ python -m backend.models.tfidf_baseline
'Absolutely brilliant service, thank you so much!' -> {'label': 'Positive', ...}
```

Metrics were unchanged (81.65% accuracy), confirming this was purely a
serialization-path problem and not a behaviour change.

## What I learned

1. **A round-trip test must cross a process boundary to mean anything.** The
   original self-test reloaded the pickle inside the training process, which is
   precisely the one environment where the bug was invisible. The fix to the
   *test* is as important as the fix to the code: load the artifact from a
   different entrypoint than the one that saved it.
2. **Pickle stores references, not code.** Anything a pickled object points to —
   functions, classes, lambdas (which cannot be pickled at all) — must live in a
   stable, importable module. Never in the script you invoke.
3. **`python -m some.module` makes that module `__main__`.** This is well
   documented and still surprising in practice, because the module has a perfectly
   good importable name that it is *not* using while it runs.
4. **This is the kind of bug that ships.** Training succeeded, metrics were real,
   the self-test was green, and the artifact was committed. It would have failed
   for the first time on the machine of whoever next tried to serve it.
