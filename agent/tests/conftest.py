import httpx
import pytest
from fastapi.testclient import TestClient

from agent import api, harness
from backend.main import app


@pytest.fixture
def backend(client, monkeypatch):
    """Send the agent's API calls to the test backend, and retry without waiting."""
    base_url = f"http://testserver{httpx.URL(api.BASE_URL).path}"
    monkeypatch.setattr(api, "client", lambda: TestClient(app, base_url=base_url))
    monkeypatch.setattr(harness, "RETRY_DELAY", 0)
    return client
