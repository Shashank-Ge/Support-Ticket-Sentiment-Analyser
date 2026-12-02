# Deploying to Render + Vercel -- all free, no billing

Two services, two roles, zero cost on either of them:

| Service | Hosts | Why this one |
|---|---|---|
| **Render** | The whole FastAPI backend -- TF-IDF, BERT (quantized ONNX, in-process), auth, rate limiting | Free tier, PRD's own recommendation for the API |
| **Vercel** | The React frontend | Free tier, PRD's own recommendation, fast static hosting |

This used to be three services with a Hugging Face Space running BERT
directly (Caveat 58). Hugging Face later made free CPU Spaces PRO-only, which
broke that plan -- the fix was not a third free host, but removing BERT's
memory footprint enough to run it in Render's own 512MB free process: a
dynamically-quantized ONNX export (~105MB vs ~418MB fp32) served by
`onnxruntime` + `tokenizers`, neither of which needs torch or transformers.
See [`Challenges and Caveats/62`](../Challenges%20and%20Caveats/62-hf-spaces-pricing-change-onnx-fix.md)
for the full story. A Hugging Face **model repo** (not a Space) is still
used, exactly as it already was for the TF-IDF-era BERT weights (Caveat 56)
-- just to host a file too big for GitHub, which involves no Spaces pricing
at all.

All commands below assume you are already logged in to each CLI (`vercel
login`, `huggingface-cli login`) or have exported `RENDER_API_KEY` --
credentials are never typed into chat, only into each tool's own prompt.

## 1. Export BERT to quantized ONNX, and push it to the Hub

```bash
cd PROJECT
.venv/Scripts/python.exe -m backend.training.export_onnx
.venv/Scripts/python.exe -m backend.training.push_onnx_to_hub yourname/support-ticket-bert-onnx
```

The first command reads `backend/saved_models/bert/` (produced by
`train_bert.py`) and writes a quantized `model.quant.onnx` + tokenizer to
`backend/saved_models/bert_onnx/`. The second pushes that folder to a public
Hugging Face **model** repo -- same "GitHub's 100MB limit blocks this" reason
as Caveat 56, just for a ~105MB file instead of a ~418MB one. Prints the live
URL on success.

## 2. Deploy the backend to Render

Render blueprints (`render.yaml`, at the repo root) are read when you connect
a GitHub repo through the dashboard -- there is no pure-CLI path for a brand
new service, which is why this one step needs a browser click rather than a
command:

1. render.com dashboard -> **New +** -> **Blueprint** -> connect this
   repository (`Support-Ticket-Sentiment-Analyser`).
2. Render detects `render.yaml` automatically and proposes one service,
   `sentiment-classifier-api`. Click **Apply**.
3. Once created, open the service -> **Environment** and set:
   - `BERT_ONNX_REPO_ID` to the repo id from step 1 (e.g.
     `yourname/support-ticket-bert-onnx`)
4. First deploy installs `requirements-render.txt` (onnxruntime + tokenizers,
   no torch/transformers) in well under a minute, then downloads the ~105MB
   ONNX file from the Hub once at startup.
5. Verify: `curl https://<your-service>.onrender.com/api/v1/health` -- both
   `bert_model_loaded` and `tfidf_model_loaded` should read `true`.

(If you do have a paid Hugging Face PRO subscription and would rather run a
Space, `BERT_SPACE_URL` / `BERT_SPACE_API_KEY` still work and take priority
over `BERT_ONNX_REPO_ID` -- see `hf_space/` and `backend/models/bert_remote.py`.)

## 3. Deploy the frontend to Vercel

```bash
cd PROJECT/frontend
vercel link        # first time only -- creates/links the Vercel project
vercel env add VITE_API_BASE_URL production
# paste: https://<your-render-service>.onrender.com/api/v1
vercel --prod
```

`vercel.json` (already in this folder) adds the one thing a plain static Vite
build needs that Vercel does not do by default: a rewrite sending every path
back to `index.html`, so a direct link to `/dashboard` or `/report` is
handled by React Router client-side instead of Vercel returning a 404 for a
file that does not literally exist at that path.

## 4. Close the loop: point the backend's CORS at the real frontend URL

Back in the Render dashboard, set `ALLOWED_ORIGINS` to the Vercel URL from
step 3 (e.g. `https://your-project.vercel.app`) and redeploy. Until this is
set, the deployed frontend's requests will be blocked by the backend's CORS
policy -- it only trusts `localhost:3000` by default (see `backend/config.py`).

## 5. Optional: enable AI-polished Insights

`POST /api/v1/insights` works correctly with zero setup -- root-cause themes,
the priority grid, and appreciation points are all computed offline for free
(`backend/insights.py`). Setting `GROQ_API_KEY` additionally asks an LLM to
polish that same data into better prose and more specific fixes (see
`backend/llm_polish.py`); skip this section entirely if that's not needed.

1. Get a free key (no credit card) at [console.groq.com](https://console.groq.com) -> **API Keys** -> **Create API Key**.
2. Render dashboard -> the backend service -> **Environment** -> add `GROQ_API_KEY`.
3. Redeploy. The key never reaches the frontend or the extension -- both
   call *this* backend's `/insights` endpoint, never Groq directly.
4. Verify: `curl -X POST https://<your-service>.onrender.com/api/v1/insights -d '{"results":[...]}' -H "Content-Type: application/json"` and check `"ai_polished": true` in the response.

## What "done" looks like

- `https://<your-project>.vercel.app` loads the dashboard
- Submitting a ticket there gets a real prediction, routed Vercel -> Render
  (BERT served in-process via the quantized ONNX model) -> back -- confirms
  steps 1-4 all actually connected
- `GET https://<your-service>.onrender.com/api/v1/metrics` returns the same
  real numbers as the local demo

## Known limitations of the free tier

Render's free web services sleep after a period of inactivity and take
roughly 20-60 seconds to wake on the next request -- the first prediction
after a quiet period will be slow (the process cold-starting and
re-downloading the ONNX file from the Hub cache), not broken. This is a
platform property of the free tier, not a bug in this project -- the same
tradeoff the PRD's own deployment section (16) anticipates.
