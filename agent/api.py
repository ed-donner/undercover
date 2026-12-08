"""The agent's only way to reach UnderCover: the backend's API."""

from typing import Any

import httpx

BACKEND_URL = "http://localhost:8000"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def get(path: str) -> Any:
    """GET a backend path and return its JSON, raising on an error."""
    with backend() as client:
        response = client.get(path)
    response.raise_for_status()
    return response.json()


def post(path: str, body: dict[str, Any]) -> Any:
    """POST to a backend path and return its JSON, raising on an error."""
    with backend() as client:
        response = client.post(path, json=body)
    response.raise_for_status()
    return response.json()


def get_reply(path: str) -> str:
    """GET a backend path and return its reply as text, even an error."""
    with backend() as client:
        return client.get(path).text


def post_reply(path: str, body: dict[str, Any]) -> str:
    """POST to a backend path and return its reply as text, even a refusal."""
    with backend() as client:
        return client.post(path, json=body).text


def post_or_refusal(path: str, body: dict[str, Any]) -> str | None:
    """POST to a backend path; return the refusal as text, or None on success."""
    with backend() as client:
        response = client.post(path, json=body)
    return None if response.is_success else response.text
