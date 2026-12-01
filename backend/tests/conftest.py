from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import exchange
from backend.main import app

ECB_SAMPLE = """<gesmes:Envelope><Cube><Cube time='2026-11-30'>
<Cube currency='USD' rate='1.0894'/><Cube currency='JPY' rate='163.21'/>
</Cube></Cube></gesmes:Envelope>"""


@pytest.fixture(autouse=True)
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give every test its own database file."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("UNDERCOVER_DB", str(path))
    return path


@pytest.fixture(autouse=True)
def ecb(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every test the ECB's rates without going to the network."""
    monkeypatch.setattr(exchange, "fetch", lambda: ECB_SAMPLE)
    monkeypatch.setattr(exchange, "RATES", {})


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A client for the backend, started up on the test's database."""
    with TestClient(app) as client:
        yield client
