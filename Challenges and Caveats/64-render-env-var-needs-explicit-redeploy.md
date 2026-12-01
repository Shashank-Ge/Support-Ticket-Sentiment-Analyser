# Caveat 64 — a Render env-var update via the API doesn't restart the service; CORS silently stayed stale

**Severity:** Low — a few minutes of confusion, no data or correctness impact
**Status:** Resolved

## What happened

After deploying the frontend to Vercel, its requests to the Render backend
failed with `net::ERR_FAILED, CORS (MissingAllowOriginHeader)` even though
`ALLOWED_ORIGINS` had just been set (via Render's API, `PUT .../env-vars`) to
include the Vercel URL, and the service showed a `live` deploy from minutes
earlier.

## Why it happened

Render's dashboard UI triggers an automatic restart when you save an
environment variable change. The REST API's `PUT /env-vars` endpoint does
**not** — it updates the stored config but leaves the already-running process
alone, still holding whatever `os.environ` it read at its *last* startup.
`backend/config.py` reads `ALLOWED_ORIGINS` once, at import time, so the
running process kept serving CORS decisions based on the old value
indefinitely. An explicit `POST .../restart` call did complete (confirmed in
the logs: a new `Starting Support-Ticket Sentiment Classifier API` line), but
CORS was *still* stale afterward — a plain restart on this plan appears to
reuse the previous build's captured environment rather than reloading it. A
full `POST .../deploys` (a real redeploy, which rebuilds and starts a fresh
process) is what actually picked up the new value.

## The fix

Trigger an actual deploy, not just a restart, after any env-var change made
through the API: `POST /v1/services/{id}/deploys`. Verified by sending a
request with an explicit `Origin` header and checking for
`access-control-allow-origin` in the raw response headers (`curl -i`) rather
than trusting the frontend's UI state, which requires a page reload. Fixed
by doing exactly that; `/health` with a matching `Origin` header then
returned the header correctly.

## What I learned

**A platform's dashboard and its API are not guaranteed to have identical
side effects for "the same" action.** "Set an env var" sounds like one
operation; here it was actually two different operations depending on which
interface performed it, and only one of them happened to restart the
process. The fix was not to assume either does, and instead confirm the
effect directly (raw response headers for the literal request shape that
was failing) rather than trusting a deploy's `status: live` to mean
"today's configuration is now in effect."
