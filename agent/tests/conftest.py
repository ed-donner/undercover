import pytest
from fastapi.testclient import TestClient

from agent import api, harness
from backend.main import app


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(
        api, "client", lambda: TestClient(app, base_url="http://testserver/api")
    )
    monkeypatch.setattr(harness, "RETRY_DELAY", 0)
