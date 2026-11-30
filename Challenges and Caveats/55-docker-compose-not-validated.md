# Caveat 55 — Docker images build successfully; runtime (`docker run`) is not currently verified

**Impact:** Low — the build (the harder half) is proven; the run step is
blocked by an unrelated, self-inflicted environment issue, not a project bug
**Status:** Updated after actually attempting it (see Challenge 09)

## Current, accurate state

This caveat originally said Docker was untried. That changed: `docker compose
build` was run for real, a real build-context bug was found and fixed
(Challenge 07), and both images built successfully from the project's actual
Dockerfiles --

```
project-backend:latest   1.37GB
project-frontend:latest  311MB
```

Attempting to then run those images (`docker run`) collided with a live local
demo for memory, and an over-aggressive attempt to free that memory corrupted
Docker Desktop's WSL2 virtual disk -- a real incident, fully written up in
Challenge 09. Runtime validation was not completed after that, and repairing
Docker Desktop's VM was deliberately left for later rather than pursued
under the deadline.

## What this does and does not mean

- **Does mean:** the Dockerfiles and docker-compose.yml are real, checked,
  working build configuration -- not aspirational boilerplate.
- **Does not mean:** `docker compose up` has been confirmed to serve working
  traffic end-to-end on this machine, at this time.

## What I learned

Carried over from the original version of this caveat, and reinforced rather
than contradicted by what happened next: **"it builds" and "it runs" are
different claims**, and so is "it ran once" versus "it runs now" -- state
changes, and a caveat has to track what is actually true at the moment it is
read, not what was true when it was first written. This file was rewritten
rather than left stale the moment the facts underneath it changed twice in
one night.
