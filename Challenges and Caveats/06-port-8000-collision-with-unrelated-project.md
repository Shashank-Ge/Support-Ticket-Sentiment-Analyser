# Challenge 06 — Port 8000 was occupied by an unrelated project during integration testing

**Severity:** Low (caught immediately, no data or progress lost)
**Hit at:** Hour 2, first end-to-end integration test after BERT training finished
**Status:** Resolved — documented as an operational note for running the demo

## What happened

After BERT training finished, starting the backend for a real end-to-end test
(`uvicorn backend.main:app --port 8000`) failed:

```
ERROR: [Errno 10048] error while attempting to bind on address
('127.0.0.1', 8000): [winerror 10048] only one usage of each socket
address (protocol/network address/port) is normally permitted
```

The app had already logged "Models ready: bert, tfidf" — both models loaded
correctly — and only failed at the final bind step, so for a moment this looked
like it might be a deeper problem with the app itself rather than an environment
collision.

## Why it happened

Port 8000 is FastAPI/Uvicorn's conventional default, used by countless tutorials
and generated projects — including, as it turned out, a completely unrelated
project on the same machine (`OJT-maker`, a logbook/journal tool in a different
folder under a different course), which was already running its own `uvicorn
main:app --reload` on that port.

Checking the actual process behind the port (`netstat -ano` for the PID, then
`Get-CimInstance Win32_Process` for its command line) confirmed this immediately
and ruled out any bug in this project's own code.

## How it was resolved

The other project's server was left untouched — it belongs to different work and
there was no reason to assume it was safe to kill. This project's backend was
instead started on an alternate port (`8001`) for the integration test, which
completed successfully end-to-end (health, predict, batch, metrics, error paths
all verified against the live, fully-loaded models).

For actual demo day, the fix is operational rather than a code change: whatever
else might be bound to 8000 needs to be stopped first, or the backend needs to be
started on a different port with the frontend's `VITE_API_BASE_URL` updated to
match. Documented directly in the setup instructions (`PROJECT/README.md`).

## What I learned

1. **A clean startup log followed by a failure is a strong signal to check the
   environment before the code.** Both models loading correctly and logging
   "ready" meant the application logic had already succeeded; only the final,
   unrelated bind step failed -- a useful habit for reading logs in the right
   order rather than assuming the last line printed is the first thing to doubt.
2. **Identify a process before deciding what to do about it.** `netstat` gives a
   PID; the PID's actual command line is what tells you whether it is safe to
   touch. Two unrelated projects both defaulting to port 8000 is common enough
   that assuming "something on 8000 must be mine" would have been a real mistake
   here.
3. **A port collision is an environment fact to document, not a bug to silently
   route around.** Noting it plainly in the README (which port is required, how
   to check, how to work around it) costs one paragraph and saves the next person
   -- including whoever runs this for the demo -- a confusing repeat of the same
   investigation.
