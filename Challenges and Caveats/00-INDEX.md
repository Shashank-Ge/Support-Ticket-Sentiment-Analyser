# Challenges Faced & Honest Caveats

A running log of every real problem hit while building the Support-Ticket Sentiment
Classifier, and every known limitation of the finished system.

**Why this document exists:** a project that reports only its successes is not
credible. Knowing where your own system is weak, and being able to explain why, is
the difference between a demo and engineering.

Each entry follows the same four-part shape:
**What happened → Why it happened → How it was resolved → What I learned.**

## Index

### Challenges (problems hit and solved)
| # | Challenge | Severity | Status |
|---|---|---|---|
| 01 | GLUE dataset shorthand `load_dataset("glue","sst2")` no longer works | Blocker | Resolved |
| 02 | No usable GPU — BERT fine-tuning had to run on CPU | High | Mitigated |
| 03 | HF Dataset lazy Column rejected by tokenizer's strict `isinstance` check | Medium | Resolved |
| 04 | Training crashed from memory exhaustion caused by concurrent work | High | Resolved |
| 05 | Saved TF-IDF `.pkl` only loaded from the script that created it | High | Resolved |
| 06 | Port 8000 occupied by an unrelated project during integration testing | Low | Resolved |
| 07 | docker-compose build context did not match backend/Dockerfile's expectations | Medium | Resolved |
| 08 | Two explainability bugs that failed silently (SDPA attention, LIME label default) | Medium | Resolved |
| 09 | Validating Docker too aggressively corrupted Docker Desktop's WSL VM | Medium | Partially resolved |

### Caveats (known limitations of the delivered system)
| # | Caveat | Impact |
|---|---|---|
| 51 | Domain mismatch: trained on movie reviews, deployed for support tickets | Medium |
| 52 | GLUE `test` split is unlabelled, so all metrics use the 872-row dev split | Low |
| 53 | BERT training data subsampled to fit the CPU time budget | Medium |
| 54 | TF-IDF baseline lands below the PRD's 83% target; honest tuning made it worse | Low |
| 55 | Docker images build successfully; runtime (`docker run`) unverified | Low |
| 56 | GitHub's 100MB file limit blocks the 418MB BERT weights from a git-based deploy | Medium |
| 57 | UI redesign implemented fully via tokens; new dependencies deliberately skipped | Low |
| 58 | Render's free-tier RAM can't hold BERT; inference moved to a free Hugging Face Space | Medium |
| 59 | Full-spec BERT retrain (67k rows, 3 epochs) takes ~12h CPU, not the PRD's "2-4h" | Informational |
| 60 | A more rigorous TF-IDF re-investigation (5-fold CV, 5 architectures) confirms caveat 54 instead of overturning it | Low |
| 61 | "Obsidian" frontend redesign v2 — validated dark palette, motion, command palette, route code-splitting | Informational |
| 62 | Hugging Face made free CPU Spaces PRO-only; fixed by quantizing BERT to ONNX instead of hunting for another host | Medium |
| 63 | ONNX deploy worked but sat at 88% of Render's free RAM; trimmed an unneeded `datasets` import + tuned the ONNX memory arena | Low |
| 64 | Render env-var update via the API doesn't restart the service; a real redeploy was needed to pick up CORS config | Low |
| 65 | Extension's scrape cap was exhausted by checkout/legal UI text before reaching reviews on a real Amazon page; partially fixed, residual gap is honest model domain mismatch | High |
| 66 | `docker-compose.yml` set a Vite build-time var at runtime (no effect); no `.dockerignore` existed anywhere | Low |

---
*Log started 2026-11-30. Entries added in the order they were encountered.*
