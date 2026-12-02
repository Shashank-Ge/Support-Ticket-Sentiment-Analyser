# Caveat 66 — `docker-compose.yml` set a Vite build-time variable at runtime, and no `.dockerignore` existed anywhere

**Impact:** Low (the frontend container still worked by coincidence; a real
misconfiguration, not a visible failure)
**Status:** Resolved

## What happened

`PROJECT/docker-compose.yml`'s frontend service set `VITE_API_BASE_URL` under
`environment:` — a runtime environment variable on the running container. It
had zero actual effect: `npm run build` already happened at image-build time,
long before that `environment:` block is ever read. The container appeared to
work anyway, because the value set there happened to be byte-for-byte
identical to `frontend/Dockerfile`'s own `ARG VITE_API_BASE_URL` default
(`http://localhost:8000/api/v1`) — a misconfiguration that looks like correct
configuration until the two values are ever supposed to differ (e.g. pointing
a container build at a non-default backend URL), at which point it silently
keeps using the baked-in default instead.

Separately, no `.dockerignore` existed anywhere in the repo — not at the
backend build context (`PROJECT/`, per `docker-compose.yml`'s
`context: .` for the backend service), not under `PROJECT/backend/`, and not
under `PROJECT/frontend/`. The frontend `Dockerfile`'s `COPY . .` had nothing
stopping it from sending `node_modules/` and `.git/` into the build context on
every build.

## Why it happened

Vite inlines `import.meta.env.VITE_*` values into the compiled JS bundle at
**build** time — this is a compile-time string substitution, not a runtime
lookup, unlike a server-rendered app reading `process.env` on each request.
`frontend/Dockerfile` already had the correct `ARG`/`ENV` bridge needed to
accept this as a build argument (`ARG VITE_API_BASE_URL` /
`ENV VITE_API_BASE_URL=$VITE_API_BASE_URL`, read before `RUN npm run build`),
but `docker-compose.yml` never passed it as a `build.args:` value — it was
set under `environment:` instead, which only affects the container process
Vite's own build step never sees.

The missing `.dockerignore` files were a plain oversight: nothing in the
original Docker setup (Challenge 07, Caveat 55) added one, and the build
"worked" (produced a correct image) without one, so there was no failure to
notice — just a slower build and a larger context upload than necessary, and
a latent risk of a stray `.env` or `node_modules/` ending up copied into an
image layer.

## The fix

Moved `VITE_API_BASE_URL` from the frontend service's `environment:` to its
`build.args:` in `docker-compose.yml`, so it actually reaches the build step
that can do something with it. No `frontend/Dockerfile` change was needed —
its `ARG`/`ENV` bridge was already correct, just never wired up from the
compose file.

Added four `.dockerignore` files: the repo root and `PROJECT/` (the real
backend build context — `.venv/`, `__pycache__/`, the heavy/regenerated BERT
artifacts already excluded from git, `logs/`), `PROJECT/backend/` (defensive —
the backend image is not actually built with `context: backend/` today, but
this covers it if that ever changes), and `PROJECT/frontend/`
(`node_modules/`, `dist/`, `.git/`, `.env*`). `tfidf_pipeline.pkl` and
`metrics_report.json` were deliberately NOT excluded from the backend
context: `backend/Dockerfile` bakes them in on purpose so the image can serve
the TF-IDF baseline before `backend/saved_models/` is volume-mounted at
runtime.

## What I learned

1. **A config value that happens to match its own default is not proof the
   config is wired correctly.** This bug produced no error and no visibly
   wrong behavior in the default case — it would only misbehave the moment
   someone needed the two values to actually differ, which is exactly the
   kind of bug that survives a demo and breaks for the next person who
   changes one number.
2. **Build-time vs. runtime is the same category of mistake across totally
   different stacks.** This is the Vite-specific version of a config lesson
   this project has already hit once in a different shape (Caveat 64: a
   Render env-var API update not restarting the process it's meant to affect)
   — "when is this value actually read" matters as much as "is this value
   set," and the two can silently diverge.
