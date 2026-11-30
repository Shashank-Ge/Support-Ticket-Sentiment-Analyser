"""In-memory per-IP rate limiting middleware -> HTTP 429 (PRD section 8.3).

Scope note, stated plainly because it matters more than the code: this is a
single-process, in-memory limiter. It does NOT survive a restart and it does
NOT coordinate between workers, so running uvicorn with --workers 4 would give
each worker its own independent budget. A real deployment would keep counters
in Redis so every worker shares them.

That is the right trade-off here: the PRD asks for a functional 429 response,
this project runs as one uvicorn process, and a Redis dependency would be more
infrastructure than the whole rest of the backend.

Algorithm: sliding window. Each client IP keeps a deque of request timestamps;
on each request, timestamps older than the window are discarded from the left
and the remaining count is compared against the limit. Unlike a fixed window
(reset at :00 every minute) this cannot be gamed by sending the full quota at
the end of one window and again at the start of the next.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW_SECONDS

# Paths that are never rate limited. Swagger and the health check are polled by
# tooling (and by the browser loading /docs, which fetches openapi.json), and
# counting those against a user's prediction budget would be surprising.
_EXEMPT_PATHS = frozenset({"/docs", "/redoc", "/openapi.json", "/favicon.ico"})


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rejects a client that exceeds `limit` requests per `window` seconds."""

    def __init__(
        self,
        app,
        limit: int = RATE_LIMIT_REQUESTS,
        window_seconds: int = RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        super().__init__(app)
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _client_key(self, request: Request) -> str:
        """Identify the caller.

        `request.client.host` is the direct peer. Behind a reverse proxy that
        would be the proxy's own IP for every user, so X-Forwarded-For is
        preferred when present -- taking the first entry, which is the original
        client. (Worth knowing: that header is client-controlled and trivially
        spoofable, so this is adequate for a demo but is not a security
        control.)
        """
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next):
        if request.url.path in _EXEMPT_PATHS:
            return await call_next(request)

        key = self._client_key(request)
        now = time.monotonic()  # monotonic: immune to system clock adjustments
        timestamps = self._hits[key]

        # Drop everything that has fallen out of the sliding window.
        cutoff = now - self.window_seconds
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

        if len(timestamps) >= self.limit:
            retry_after = max(1, int(timestamps[0] + self.window_seconds - now))
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": (
                        f"Rate limit exceeded: at most {self.limit} requests per "
                        f"{self.window_seconds} seconds. Retry in {retry_after}s."
                    )
                },
                # The standard header telling a well-behaved client how long to
                # back off, instead of making it guess and retry-storm.
                headers={"Retry-After": str(retry_after)},
            )

        timestamps.append(now)
        return await call_next(request)
