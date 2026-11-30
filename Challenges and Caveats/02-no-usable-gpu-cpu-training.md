# Challenge 02 — No usable GPU, so BERT had to fine-tune on CPU

**Severity:** High (affects whether the primary model can be trained at all)
**Hit at:** Hour 0, hardware audit
**Status:** Mitigated — training completed on CPU within the time budget

## What happened

The PRD estimates BERT fine-tuning at **~15-20 minutes on a GPU** versus
**~2-4 hours on CPU**, and recommends Google Colab's free GPU tier if no local GPU
is available. An audit of the development machine found:

```
GPU 0: NVIDIA Quadro P620   (~2 GB VRAM, Pascal, 512 CUDA cores)
GPU 1: Intel UHD Graphics 630 (integrated, not usable for training)
CPU:   12 cores
torch: 2.11.0+cpu   -> torch.cuda.is_available() == False
```

So there *is* an NVIDIA GPU, but it is unusable for this task for two reasons:

1. **Not enough VRAM.** Fine-tuning `bert-base-uncased` (110M parameters) at the
   PRD's batch size of 32 needs roughly 6 GB of VRAM — weights, gradients, AdamW's
   two optimizer states per parameter, plus activations for the backward pass. A
   2 GB card runs out of memory immediately.
2. **The installed PyTorch is a CPU-only build.** Switching to a CUDA build is a
   ~2.5 GB download, and the payoff would be a 512-core Pascal card that is only
   modestly faster than 12 modern CPU cores anyway.

## How it was resolved

Rather than fight the hardware, the training script was optimised so that CPU
training fits comfortably inside the time budget. Three changes, none of which cost
accuracy:

| Optimisation | Effect |
|---|---|
| **Dynamic padding** instead of fixed `max_length=128` | The single biggest win. SST-2 sentences average **9.4 words**, so padding everything to 128 tokens means ~93% of the compute is spent processing padding. Padding each batch only to its own longest row cuts the work by roughly 8x. |
| `max_length=64` ceiling (longest sentence is 52 words) | Truncates nothing in practice, but caps worst-case batch cost. |
| `torch.set_num_threads` tuned to leave cores free | Training runs in the background while the API and frontend are built, without freezing the machine. |

The training run was then launched **in the background early**, so the ~1.5 hours of
CPU work overlapped with building the FastAPI backend and React frontend instead of
blocking them. The TF-IDF baseline was trained first (it takes ~2 minutes), which
meant the API had a real working model to serve while BERT was still training.

## What I learned

1. **Profile the data before tuning the model.** The decisive optimisation came from
   a one-line statistic — mean sentence length of 9.4 words against a configured
   sequence length of 128. The PRD's `max_length=128` is a sensible generic default,
   but it was wrong *for this dataset*, and measuring the data is what revealed it.
   Padding is real compute: the GPU/CPU does the full matrix multiplication over
   padding tokens and then throws the results away.
2. **Schedule around your longest-running task.** Training is the critical path and
   it is non-interactive. Starting it early and building other components in
   parallel converted 1.5 hours of dead waiting into 1.5 hours of progress.
3. **Hardware specs need interpreting, not just reading.** "There is an NVIDIA GPU
   in this machine" and "this machine can fine-tune BERT" are different claims. VRAM
   capacity, not GPU presence, was the binding constraint.
4. **Always have the cheap model working first.** The TF-IDF baseline trains in
   minutes and de-risked the entire backend: every endpoint could be built and
   tested against a real model long before BERT finished.
