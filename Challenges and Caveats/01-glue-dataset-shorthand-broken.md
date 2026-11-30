# Challenge 01 — The PRD's own dataset-loading code was broken

**Severity:** Blocker (nothing else in the project can start without data)
**Hit at:** Hour 1, environment setup
**Status:** Resolved

## What happened

The PRD specifies this exact code to load the dataset (section 6.2):

```python
from datasets import load_dataset
dataset = load_dataset("glue", "sst2")
```

Running it crashed:

```
huggingface_hub.errors.HfUriError: Invalid HF URI
'hf://datasets/glue@bcdcba79.../.huggingface.yaml'.
Repository id must be 'namespace/name', got 'glue'.
```

## Why it happened

Hugging Face used to allow **bare dataset names** as a shorthand for a set of
"canonical" datasets it hosted directly — `"glue"`, `"imdb"`, `"squad"`. Those
shortcuts were backed by loading *scripts* that Hugging Face maintained.

Since then, the Hub moved every dataset to the uniform `namespace/name` form and
removed script-based loading (it was a security problem: loading a dataset meant
executing arbitrary downloaded Python). The `datasets` library now requires the
fully-qualified name, and the error is the URI parser refusing a repo id with no
namespace in it.

This is the risk the PRD itself listed as *"SST-2 dataset structure changes —
Likelihood: Low"* in section 16. It was not low. It was already broken on day one.

## How it was resolved

Found the canonical namespaced repo and used that instead:

```python
dataset = load_dataset("nyu-mll/glue", "sst2")
```

`nyu-mll` is New York University's Machine Learning for Language lab — the group
that actually created the GLUE benchmark. Verified the loaded data matches the
PRD's stated figures exactly:

| Split | Rows loaded | PRD expectation | Match |
|---|---|---|---|
| train | 67,349 | ~67,000 | yes |
| validation | 872 | ~872 | yes |
| test | 1,821 | (not stated) | - |

## What I learned

1. **Verify your data loads before you build anything on top of it.** This was the
   first command run in the project, deliberately, to de-risk the single dependency
   every other component sits on. Finding it in hour 1 cost 10 minutes; finding it
   in hour 8 would have cost the day.
2. **Documentation and tutorials rot faster than code.** Any ML tutorial written
   more than a year ago will contain at least one dead API call. The fix is to read
   the *error message* properly — this one literally stated the required format
   (`Repository id must be 'namespace/name'`) and named the offending value.
3. **Pin your dependency versions.** The PRD's own mitigation for this risk was
   "pin the `datasets` library version", which is correct advice that only helps if
   you do it *before* the break. Our `requirements.txt` pins versions for this reason.
