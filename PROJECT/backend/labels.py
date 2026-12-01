"""The label <-> name mapping, in a module with zero heavy dependencies.

Why this exists, and why it is not just two constants left inside
`backend/data/data_loader.py`: this exact mapping is needed on the live
inference path (every prediction response, LIME, attention explanation), but
`data_loader.py` does `from datasets import load_dataset` at module level --
pulling in HuggingFace `datasets` and its dependency tree (notably pyarrow)
purely so three serving-path modules could read two string constants.
Measured as a real contributor to Render's free-tier 512MB process sitting
uncomfortably close to its limit (Caveat 63) -- not a style preference.

`data_loader.py` re-exports both names from here, so training code is
unaffected and still has exactly one place to import them from.
"""

from __future__ import annotations

# This ordering is defined by the dataset itself -- ClassLabel(names=
# ['negative', 'positive']) -- and must never be guessed. Duplicated as a
# plain constant here (rather than read from the dataset at serving time)
# precisely so reading it never requires loading the dataset library.
LABEL_NAMES = ["Negative", "Positive"]


def label_to_name(label_id: int) -> str:
    """Convert a numeric prediction (0 or 1) into "Negative" or "Positive"."""
    return LABEL_NAMES[label_id]
