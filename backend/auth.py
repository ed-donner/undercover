"""Verify Supabase access tokens and resolve their UnderCover handler."""

import os
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient


@lru_cache(maxsize=1)
def _jwks_client(url: str) -> PyJWKClient:
    """Build the public-key client for the configured Supabase project."""
    return PyJWKClient(f"{url.rstrip('/')}/auth/v1/.well-known/jwks.json")


def verify_supabase_token(authorization: str | None = Header(default=None)) -> str:
    """Verify a Supabase access token and return its email address."""
    url = os.getenv("VITE_SUPABASE_URL")
    if not url or not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sign in to continue")
    try:
        token = authorization.removeprefix("Bearer ")
        key = _jwks_client(url).get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            leeway=30,
        )
    except (jwt.PyJWTError, OSError, ValueError) as error:
        raise HTTPException(401, "Your sign-in has expired. Sign in again") from error
    email = claims.get("email")
    if not isinstance(email, str):
        raise HTTPException(401, "Your sign-in token has no email address")
    return email
