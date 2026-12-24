"""Inject an isolated backend into all agent integration tests."""

import httpx
import pytest
from fastapi.testclient import TestClient

from agent import cli, main
from backend.main import create_app


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = create_app(tmp_path / "agent.sqlite3")
    with TestClient(app) as client:

        def handle(request):
            response = client.request(
                request.method,
                str(request.url),
                content=request.content,
                headers=dict(request.headers),
            )
            return httpx.Response(
                response.status_code,
                content=response.content,
                headers={"content-type": "application/json"},
            )

        def backend():
            return httpx.Client(
                base_url="http://testserver", transport=httpx.MockTransport(handle)
            )

        monkeypatch.setattr(main, "backend", backend)
        monkeypatch.setattr(cli, "backend", backend)
        yield client
