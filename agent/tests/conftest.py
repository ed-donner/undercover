from typing import Any

import pytest
from fastapi.testclient import TestClient

from agent import claim_agent, main
from backend.main import app
from backend.tests.conftest import client, database, ecb

__all__ = ["client", "database", "ecb"]


class Backend(TestClient):
    """The backend in-process, as the agent sees it over the network.

    Unlike `with TestClient(app)`, opening it does not run the backend's startup,
    which would return claims in progress to the queue.
    """

    def __enter__(self) -> "Backend":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


@pytest.fixture(autouse=True)
def backend(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the agent at the backend in-process, and retry without waiting."""
    monkeypatch.setattr(main, "backend", lambda: Backend(app))
    monkeypatch.setattr(claim_agent, "RETRY_DELAY_SECONDS", 0)
