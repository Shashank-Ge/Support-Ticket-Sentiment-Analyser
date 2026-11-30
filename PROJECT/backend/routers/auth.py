"""POST /api/v1/auth/login -- minimal JWT demo login (PRD "good-to-have").

Scope, stated up front: this is a login *demonstration*, not an auth system.
One hardcoded demo user, no registration, no database, no refresh tokens, and
-- importantly -- no other endpoint is gated behind it, because the PRD does
not ask for that. /predict, /batch and /metrics stay open so the frontend and
the evaluator can use them without a token.

What it does show, correctly: credentials are checked, a signed JWT with an
expiry is minted on success, and wrong credentials get a 401 with the standard
WWW-Authenticate header.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from jose import jwt

from backend.config import (
    DEMO_PASSWORD,
    DEMO_USERNAME,
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET_KEY,
)
from backend.schemas import ErrorResponse, LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def create_access_token(subject: str) -> str:
    """Mint a signed JWT for `subject`, expiring JWT_EXPIRE_MINUTES from now.

    `exp` is a registered JWT claim, so `jose.jwt.decode` enforces it
    automatically -- expiry is checked by the library rather than by code we
    would have to remember to write. It must be UTC: a naive local timestamp
    would expire at the wrong moment on any machine that is not on UTC.
    """
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Exchange demo credentials for a JWT",
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Incorrect username or password",
        }
    },
)
def login(request: LoginRequest):
    """Authenticate the demo user and return a bearer token.

    Demo credentials are `admin` / `password123` (the PRD's own example), both
    overridable via the `DEMO_USERNAME` / `DEMO_PASSWORD` environment variables
    documented in `.env.example`.

    No other endpoint requires this token -- see the module docstring for why.
    """
    # secrets.compare_digest instead of `==`: a plain string comparison exits
    # at the first differing byte, so its timing leaks how much of a guess was
    # correct. Overkill for a hardcoded demo password, but it is the habit that
    # matters -- and getting it wrong in real code is a genuine vulnerability.
    username_ok = secrets.compare_digest(request.username, DEMO_USERNAME)
    password_ok = secrets.compare_digest(request.password, DEMO_PASSWORD)

    # Both comparisons are evaluated before branching, so a wrong username and
    # a wrong password take the same path and cost the same time. The error
    # message is also deliberately vague about which one was wrong, so it
    # cannot be used to enumerate valid usernames.
    if not (username_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(
        access_token=create_access_token(request.username),
        token_type="bearer",
        expires_in=JWT_EXPIRE_MINUTES * 60,
    )
