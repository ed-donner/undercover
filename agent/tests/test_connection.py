"""Tests for dynamic authentication on backend requests."""

import httpx

from agent.connection import APIKeyAuth


def test_api_key_auth_reads_the_environment_for_each_request(monkeypatch):
    received = []

    def respond(request: httpx.Request) -> httpx.Response:
        received.append(request.headers.get("X-API-Key"))
        return httpx.Response(200)

    client = httpx.Client(transport=httpx.MockTransport(respond), auth=APIKeyAuth())
    monkeypatch.setenv("UNDERCOVER_API_KEY", "first-key")
    client.get("https://backend.example/first")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "second-key")
    client.get("https://backend.example/second")
    client.close()

    assert received == ["first-key", "second-key"]
