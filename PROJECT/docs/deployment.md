# Deploying to Render + Vercel + Hugging Face -- all free, no billing

Three services, three roles, zero cost on any of them:

| Service | Hosts | Why this one |
|---|---|---|
| **Hugging Face Space** | Runs the fine-tuned BERT model (~418MB) and serves predictions over HTTP | Free CPU tier is 2 vCPU / 16GB RAM -- built for hosting a model. Render's free tier (512MB RAM) cannot safely hold BERT's weights alongside the rest of the API -- see Caveat 58. |
| **Render** | The FastAPI backend (TF-IDF, auth, rate limiting, and a thin proxy to the Space for BERT) | Free tier, PRD's own recommendation for the API |
| **Vercel** | The React frontend | Free tier, PRD's own recommendation, fast static hosting |

All commands below assume you are already logged in to each CLI (`vercel
login`, `huggingface-cli login`) or have exported `RENDER_API_KEY` --
credentials are never typed into chat, only into each tool's own prompt.

## 1. Push the model to Hugging Face Hub

```bash
cd PROJECT
.venv/Scripts/python.exe -m backend.training.push_to_hub yourname/support-ticket-bert-sst2
```

Replace `yourname/...` with your actual Hugging Face username and a repo
name of your choice. Prints the live URL on success. (See Caveat 56: GitHub
rejects any file over 100MB, so the weights have to live somewhere built for
hosting model artifacts.)

## 2. Deploy the BERT inference Space

```bash
cd PROJECT
.venv/Scripts/python.exe -m hf_space.deploy_space yourname/support-ticket-bert-space
```

This creates a Docker-SDK Space from `PROJECT/hf_space/` and uploads it.
Once it finishes building (the Hugging Face dashboard shows build logs),
open its **Settings -> Variables and secrets** and set:

| Name | Value |
|---|---|
| `BERT_HF_REPO_ID` | The repo id from step 1 |
| `SPACE_API_KEY` | A random secret: `python -c "import secrets; print(secrets.token_urlsafe(32))"` |

Verify: `curl https://yourname-support-ticket-bert-space.hf.space/health`

This Space is why Render's backend never installs torch or transformers --
see `PROJECT/backend/requirements-render.txt` and
`backend/models/bert_remote.py`.

## 3. Deploy the backend to Render

Render blueprints (`render.yaml`, at the repo root) are read when you connect
a GitHub repo through the dashboard -- there is no pure-CLI path for a brand
new service, which is why this one step needs a browser click rather than a
command:

1. render.com dashboard -> **New +** -> **Blueprint** -> connect this
   repository (`Support-Ticket-Sentiment-Analyser`).
2. Render detects `render.yaml` automatically and proposes one service,
   `sentiment-classifier-api`. Click **Apply**.
3. Once created, open the service -> **Environment** and set:
   - `BERT_SPACE_URL` to the Space's URL from step 2 (e.g.
     `https://yourname-support-ticket-bert-space.hf.space`)
   - `BERT_SPACE_API_KEY` to the same value as the Space's `SPACE_API_KEY`
4. First deploy installs the slim requirements set (no torch/transformers --
   see `requirements-render.txt`) in well under a minute.
5. Verify: `curl https://<your-service>.onrender.com/api/v1/health`

## 4. Deploy the frontend to Vercel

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

## 5. Close the loop: point the backend's CORS at the real frontend URL

Back in the Render dashboard, set `ALLOWED_ORIGINS` to the Vercel URL from
step 4 (e.g. `https://your-project.vercel.app`) and redeploy. Until this is
set, the deployed frontend's requests will be blocked by the backend's CORS
policy -- it only trusts `localhost:3000` by default (see `backend/config.py`).

## What "done" looks like

- `https://<your-project>.vercel.app` loads the dashboard
- Submitting a ticket there gets a real prediction, routed Vercel -> Render
  -> Hugging Face Space -> back -- confirms steps 1-5 all actually connected
- `GET https://<your-service>.onrender.com/api/v1/metrics` returns the same
  real numbers as the local demo

## Known limitations of the free tiers

Both Render's free web services and Hugging Face's free Spaces sleep after a
period of inactivity and take roughly 20-60 seconds to wake on the next
request -- the first prediction after a quiet period will be slow, not
broken. `backend/models/bert_remote.py`'s timeout (`BERT_SPACE_TIMEOUT_SECONDS`,
default 60s) is sized for this. This is a platform property of the free
tiers, not a bug in this project -- the same tradeoff the PRD's own
deployment section (16) anticipates for Render's free plan.
