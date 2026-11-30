# Challenge 04 — Training crashed from memory exhaustion caused by concurrent work

**Severity:** High (lost an in-progress training run; forced a scope cut under a tightened deadline)
**Hit at:** Hour 2, ~8% into the first BERT training attempt
**Status:** Resolved — training restarted with reduced scope and stricter process discipline

## What happened

While BERT fine-tuning was running in the background (step 50/625, loss
dropping normally), a notebook-generation script was run concurrently to
build the data-exploration notebook. Both processes were alive at once
alongside two other active agents (one building the FastAPI backend, one
building the React frontend). Training crashed:

```
RuntimeError: [enforce fail at alloc_cpu.cpp:117] data. DefaultCPUAllocator:
not enough memory: you tried to allocate 4128768 bytes.
```

A 4MB allocation failing is the signature of a system that is simply out of
memory overall, not a sign that any single process asked for too much at
once.

## Why it happened

The machine has 16GB of RAM. At the moment of the crash, free physical memory
had dropped to roughly 4GB, with five things competing for it simultaneously:

| Process | Approx. footprint |
|---|---|
| BERT training (model + AdamW optimizer state: weights, gradients, two momentum buffers per parameter) | ~2-3 GB |
| A freshly-spawned Jupyter kernel (matplotlib + pandas + the notebook's own imports) | several hundred MB, spiking during plot rendering |
| Backend-building agent (Python processes: likely running pytest/uvicorn) | variable |
| Frontend-building agent (Node/npm: `npm install` and a Vite dev server) | variable, npm installs can spike significantly |
| The IDE / editor / OS baseline | several GB |

None of these alone was unreasonable. Stacked at the same moment, they
exceeded available memory, and the lowest-priority/most-recently-allocating
process (the training loop, mid-forward-pass) was the one that lost the
allocation race.

## How it was resolved

1. **Immediate:** stopped running any additional memory-heavy local process
   (notebook execution in particular) while training is active. Training now
   runs alone, as the single big consumer, with everything else kept light
   until it finishes.
2. **Deadline also moved up** (project review moved from 8am to 5am) in the
   same window, which independently required cutting training time. Combined
   fix: dropped `EPOCHS` from 2 to 1 on the 20,000-example subsample, which
   both roughly halves the training window AND halves the peak duration
   during which a memory spike from something else could collide with it.
3. Training was relaunched from scratch (the lost ~8% of epoch 1 was ~5
   minutes of work -- not a serious setback on its own; the bigger risk was
   not noticing a second crash in time).

## What I learned

1. **A long-running background job and ad-hoc exploratory work are not free
   to run side by side just because they are logically unrelated.** They
   share one resource -- machine memory -- that has no notion of which task
   is more important. The scheduler does not know the training run took 20
   minutes to get to 8% progress and the notebook took 10 seconds to write;
   it just serves whoever asks first.
2. **Treat the critical-path background job as exclusive access to memory
   headroom until it finishes, or until you've confirmed real slack exists.**
   Checking free memory before launching something new costs one command and
   would have caught this before it happened, not after.
3. **A tight deadline is also a resource-allocation problem, not just a
   time-management one.** When the available time shrank, the right response
   was the same lever that also fixed the memory problem: do less work per
   training run, rather than trying to force the original plan through a
   smaller window under more contention.
