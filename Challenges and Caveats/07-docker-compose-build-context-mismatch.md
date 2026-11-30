# Challenge 07 — docker-compose's build context did not match the Dockerfile it was building

**Severity:** Medium (the stretch goal literally could not build)
**Hit at:** Hour 3, first real `docker compose build` attempt
**Status:** Resolved

## What happened

`docker compose build` failed immediately:

```
failed to calculate checksum of ref ...: "/backend": not found
> [backend 3/6] COPY backend/requirements.txt ./backend/requirements.txt
```

## Why it happened

`backend/Dockerfile` was written correctly, and says so in its own header
comment: it expects to be **built from the `PROJECT/` directory**, one level
above `backend/`, because its `COPY backend/requirements.txt ...` and
`COPY backend/ ./backend/` lines are paths relative to that parent directory.

`docker-compose.yml`, written separately, set:
```yaml
build:
  context: ./backend
```
-- pointing Docker's build context *at* `backend/` directly. Inside that
context, there is no `backend/` subfolder to `COPY` (the context root already
*is* that folder), so the path Docker was told to copy did not exist from
where it was standing. Two files, each individually reasonable, disagreed
about where "here" was.

A second, related mismatch was caught at the same time: the volume mount
```yaml
volumes:
  - ./backend/saved_models:/app/saved_models
```
assumed the container's app root held the model directly at `/app/saved_models`,
but the Dockerfile's actual layout (`WORKDIR /app` + `COPY backend/ ./backend/`)
puts it at `/app/backend/saved_models` instead.

## How it was resolved

Fixed in `docker-compose.yml`, not the Dockerfile (which was correct and
well-documented already):
```yaml
build:
  context: .              # PROJECT/, matching what backend/Dockerfile expects
  dockerfile: backend/Dockerfile
volumes:
  - ./backend/saved_models:/app/backend/saved_models
```

## What I learned

1. **A Dockerfile and the compose file that builds it are not independently
   correct or incorrect -- they are only correct as a pair.** Each file
   individually looked reasonable on inspection; the mismatch only existed
   between them, which is exactly the kind of bug a build actually has to be
   run to catch, not a code review.
2. **"Context" is the single most load-bearing, least visible concept in a
   Docker build.** Every `COPY` path in a Dockerfile is meaningless without
   knowing what directory the build was told to treat as the root -- and that
   information lives in the *caller* (the `docker build`/`docker compose`
   invocation), not in the Dockerfile itself.
3. **Running the actual build, not just reading the files, is how this
   project's Docker setup went from "looks right" to "is right."** This
   mirrors the project's standing rule for every other claim in it (metrics
   measured not assumed, notebooks executed not hand-typed) -- extended here
   to infrastructure: a Dockerfile is a claim about how the project runs, and
   the only way to back that claim is to actually run it.
