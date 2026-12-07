import pytest
from fastapi.testclient import TestClient

from agent import tools
from backend.main import app
from backend.seed import seed


@pytest.fixture
def client(tmp_path, monkeypatch):
    """The backend on a fresh database, which the agent's tools call in-process."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    seed()
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))
    return TestClient(app)
