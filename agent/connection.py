"""Authenticated HTTP connections to the UnderCover backend."""

import os

import httpx


class APIKeyAuth(httpx.Auth):
    """Attach the current backend key to every request."""

    def auth_flow(self, request: httpx.Request):
        key = os.getenv("UNDERCOVER_API_KEY")
        if key:
            request.headers["X-API-Key"] = key
        yield request


def backend_client(base_url: str, timeout: float) -> httpx.Client:
    """Create an HTTP client that reads its key at request time."""
    return httpx.Client(base_url=base_url, timeout=timeout, auth=APIKeyAuth())
