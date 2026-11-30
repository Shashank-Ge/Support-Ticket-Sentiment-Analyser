"""Text preprocessing shared by TF-IDF training and serving (PRD section 6.3).

This module exists for a specific and non-obvious reason: **pickle stores
functions by qualified name, not by value.**

`TfidfVectorizer(preprocessor=normalize_text)` does not embed the function's
code in the .pkl -- it stores the string path `"<module>.normalize_text"` and
re-imports it on load. When the training script is launched as
`python -m backend.training.train_tfidf`, that module's `__name__` is
`"__main__"`, so the pickle records `__main__.normalize_text`. Loading it from
anywhere else then looks for `normalize_text` in whatever module happens to be
`__main__` at that moment -- the API, a test runner, another script -- and dies
with:

    AttributeError: Can't get attribute 'normalize_text' on <module '...'>

Keeping the function HERE, in a module that is only ever imported and never
run as `__main__`, pins the recorded path to `backend.preprocessing.normalize_text`,
which resolves identically from every entrypoint. See
`Challenges and Caveats/05-pickled-preprocessor-main-module-path.md`.

The rule this generalises to: anything referenced by a pickled object must live
in a stable, importable module -- never in the script you invoke.
"""

from __future__ import annotations

import re

# Matches any character that is NOT a lowercase letter, digit or whitespace.
# Compiled once at import because this runs 67,000+ times during training and
# once per text at inference.
_NON_ALPHANUMERIC = re.compile(r"[^a-z0-9\s]")
_COLLAPSE_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """Lowercase and strip punctuation / special characters (PRD section 6.3).

    This function is the contract between training and serving. The vectorizer
    inside `tfidf_pipeline.pkl` calls it, so the exact same normalisation is
    applied to a live API request as to the training corpus. If the two ever
    drifted apart the model would be scoring differently-shaped text than it
    learned from -- a silent accuracy loss with no error message anywhere.

    Note what is deliberately NOT done: no stemming and no stopword removal.
    Stopwords carry real sentiment signal ("not", "no", "but"), and dropping
    them is a classic way to quietly break a sentiment model -- "not good"
    would become "good".

    Lowercasing happens before the punctuation regex because that pattern only
    whitelists lowercase letters; reversing the order would strip every capital.
    """
    lowered = text.lower()
    without_punctuation = _NON_ALPHANUMERIC.sub(" ", lowered)
    return _COLLAPSE_WHITESPACE.sub(" ", without_punctuation).strip()
