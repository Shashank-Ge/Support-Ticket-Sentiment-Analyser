# Deploying to Render + Vercel + Hugging Face Hub

Three services, three roles:

| Service | Hosts | Why this one |
|---|---|---|
| **Hugging Face Hub** | The fine-tuned BERT weights (~418MB) | GitHub rejects any file over 100MB -- see Caveat 56 |
| **Render** | The FastAPI backend | Free tier, PRD's own recommendation for the API |
| **Vercel** | The React frontend | Free tier, PRD's own recommendation, fast static hosting |

All commands below assume you are already logged in to each CLI (`vercel
login`, `huggingface-cli login`) or have exported `RENDER_API_KEY` --
credentials are never typed into chat, only into each tool's own prompt. See
the main project README for exactly how to do that.

## 1. Push the model to Hugging Face Hub

```bash
cd PROJECT
.venv/Scripts/python.exe -m backend.training.push_to_hub yourname/support-ticket-bert-sst2
```

This is the one manual substitution needed: replace `yourname/...` with your
actual Hugging Face username and a repo name of your choice. Prints the live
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
3. Once created, open the service -> **Environment** and set
   `BERT_HF_REPO_ID` to the repo id from step 1 (e.g.
   `yourname/support-ticket-bert-sst2`).
4. First deploy installs CPU-only torch + transformers and downloads the
   model from the Hub -- expect several minutes on Render's free tier, and a
   cold start delay (free services sleep after inactivity) on every demo
   after the first request wakes it up.
5. Verify: `curl https://<your-service>.onrender.com/api/v1/health`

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

## What "done" looks like

- `https://<your-project>.vercel.app` loads the dashboard
- Submitting a ticket there gets a real prediction from the Render-hosted
  BERT model (not a local one) -- confirms steps 1-4 all actually connected
- `GET https://<your-service>.onrender.com/api/v1/metrics` returns the same
  real numbers as the local demo

## Known limitation of the free tiers

Render's free web services sleep after 15 minutes of inactivity and take
roughly 30-60 seconds to wake on the next request -- the first prediction
after a quiet period will be slow, not broken. This is a platform property,
not a bug in this project.
