import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.store import ROOT, SEED_FILES, Store


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "pilot.sqlite3"))
    with TestClient(app) as client:
        yield client


def test_seed_queue_and_detail(client):
    response = client.get("/api/claims")
    assert response.status_code == 200
    queue = response.json()
    assert [claim["claim_id"] for claim in queue] == [
        f"CLM-{number}" for number in range(1001, 1026)
    ]
    assert {claim["status"] for claim in queue} == {"waiting"}

    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["amount_claimed_cents"] == 42000
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert all(document["content"] for document in claim["documents"])
    assert "Rome" in claim["story"]
    assert claim["plan"]["plan"] == "premium"
    assert claim["policy"]["trip"]["destination"] == "Rome, Italy"
    assert claim["customer"]["previous_claims"]
    assert client.get("/api/claims/no-such-claim").status_code == 404


def test_wording_and_api_boundaries(client):
    wording = client.get("/api/policy-wording").json()
    assert wording["version"] == "2026.1"
    assert wording["text"].count("\n## ") == 12
    for path in ("/data/evals/decisions.json", "/api/evals", "/api/claims-manual"):
        assert client.get(path).status_code == 404


def test_reopening_preserves_database(tmp_path):
    database = tmp_path / "pilot.sqlite3"
    store = Store(database)
    store.initialize()
    with store.connect(write=True) as connection:
        connection.execute(
            "UPDATE claims SET status = 'in_progress' WHERE claim_id = 'CLM-1001'"
        )
        assert {
            row["plan_id"] for row in connection.execute("SELECT * FROM plans")
        } == {"economy", "premium", "first"}
    reopened = Store(database)
    reopened.initialize()
    queue = reopened.list_claims()
    assert len(queue) == 25
    assert queue[0].claim_id == "CLM-1001"
    assert queue[0].status == "in_progress"


def test_failed_import_rolls_back_and_seed_reads_are_allowlisted(tmp_path, monkeypatch):
    seed = tmp_path / "seed"
    seed.mkdir()
    expected_files = {
        "company.json",
        "plans.json",
        "customers.json",
        "policies.json",
        "handlers.json",
        "claims.json",
        "policy_wording.md",
    }
    assert set(SEED_FILES) == expected_files
    for filename in expected_files:
        shutil.copyfile(ROOT / "data" / filename, seed / filename)
    path = seed / "claims.json"
    path.write_text(
        path.read_text(encoding="utf-8").replace("POL-2001", "missing-policy", 1),
        encoding="utf-8",
    )
    reads = []
    read_text = Path.read_text

    def record_read(path, **kwargs):
        reads.append(path.name)
        return read_text(path, **kwargs)

    monkeypatch.setattr(Path, "read_text", record_read)
    store = Store(tmp_path / "pilot.sqlite3", seed)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        store.initialize()
    assert set(reads) == expected_files
    assert store.list_claims() == []
    with store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM plans").fetchone()[0] == 0
