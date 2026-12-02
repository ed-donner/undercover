import shutil
import sqlite3
from concurrent.futures import ThreadPoolExecutor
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


CLAIM = "/api/claims/CLM-1001"
THREAD = {"thread_id": "first-run"}
DECISION = {
    **THREAD,
    "outcome": "approve",
    "payout_cents": 42000,
    "reason_sentences": [
        "The delay met the waiting period.",
        "Receipts cover the expenses.",
    ],
    "policy_section": 3,
}


def test_thread_ownership_and_release(client):
    assert client.post(f"{CLAIM}/start", json=THREAD).json()["status"] == "in_progress"
    assert client.post(f"{CLAIM}/start", json=THREAD).status_code == 200
    other = {"thread_id": "other"}
    assert client.post(f"{CLAIM}/start", json=other).status_code == 409
    assert client.post(f"{CLAIM}/release", json=other).status_code == 409
    assert (
        client.post(f"{CLAIM}/decision", json={**DECISION, **other}).status_code == 409
    )
    assert client.post(f"{CLAIM}/release", json=THREAD).json()["status"] == "waiting"
    detail = client.get(CLAIM).json()
    assert [event["event_type"] for event in detail["activity"]] == [
        "started",
        "failed",
    ]
    assert client.post(f"{CLAIM}/start", json=other).status_code == 200
    assert client.post(f"{CLAIM}/release", json=THREAD).status_code == 409


@pytest.mark.parametrize(
    "patch",
    [
        {"outcome": "maybe"},
        {"outcome": "decline"},
        {"payout_cents": 0},
        {"payout_cents": -100},
        {"payout_cents": 42000.0},
        {"reason_sentences": ["One sentence."]},
        {"reason_sentences": ["  ", "Second."]},
        {"reason_sentences": ["One.", "Two.", "Three.", "Four."]},
        {"policy_section": 42},
    ],
)
def test_invalid_decision_inputs(client, patch):
    assert client.post(f"{CLAIM}/start", json=THREAD).status_code == 200
    assert (
        client.post(f"{CLAIM}/decision", json={**DECISION, **patch}).status_code == 422
    )
    assert client.get(CLAIM).json()["decision"] is None


@pytest.mark.parametrize("amount", [99999, 100000, 100001])
def test_payment_boundary(client, amount):
    assert client.post(f"{CLAIM}/start", json=THREAD).status_code == 200
    decision = client.post(
        f"{CLAIM}/decision", json={**DECISION, "payout_cents": amount}
    )
    assert decision.status_code == 200
    assert decision.json()["decision"]["policy_title"] == "Trip Delay"
    payment_url = f"{CLAIM}/payment"
    sign_off_url = f"{CLAIM}/sign-off"
    handler = {"handler_id": "HND-01"}
    if amount > 100000:
        assert decision.json()["status"] == "waiting_for_sign_off"
        assert (
            client.post(payment_url, json={"amount_cents": amount}).status_code == 409
        )
        assert (
            client.post(payment_url, json={"amount_cents": 100000}).status_code == 409
        )
        assert client.get(CLAIM).json()["payment"] is None
        assert (
            client.post(sign_off_url, json={"handler_id": "unknown"}).status_code == 404
        )
        with client.app.state.store.connect(write=True) as connection:
            connection.execute(
                "UPDATE handlers SET can_approve_over_limit = 0 WHERE handler_id = ?",
                ("HND-02",),
            )
        assert (
            client.post(sign_off_url, json={"handler_id": "HND-02"}).status_code == 409
        )
        signed = client.post(sign_off_url, json=handler).json()
        assert signed["status"] == "decided"
        assert signed["sign_off"]["handler_id"] == "HND-01"
    else:
        assert decision.json()["status"] == "decided"
        assert client.post(sign_off_url, json=handler).status_code == 409
    assert (
        client.post(payment_url, json={"amount_cents": amount - 1}).status_code == 409
    )

    def pay():
        response = client.post(payment_url, json={"amount_cents": amount})
        assert response.status_code == 200
        return response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(pay), pool.submit(pay)
        payment = first.result()
        assert payment == second.result()
    assert payment["amount_cents"] == amount
    assert client.get(CLAIM).json()["payment"] == payment
    with TestClient(app) as restarted:
        saved = restarted.get(CLAIM).json()
        assert saved["payment"] == payment
        assert saved["decision"]["payout_cents"] == amount
        assert bool(saved["sign_off"]) is (amount > 100000)
        assert [event["event_type"] for event in saved["activity"]].count("paid") == 1


@pytest.mark.parametrize("outcome", ["decline", "refer"])
def test_payment_requires_approval(client, outcome):
    assert client.post(f"{CLAIM}/payment", json={"amount_cents": 1}).status_code == 409
    assert client.post(f"{CLAIM}/start", json=THREAD).status_code == 200
    decision = client.post(
        f"{CLAIM}/decision", json={**DECISION, "outcome": outcome, "payout_cents": 0}
    )
    assert decision.json()["status"] == "decided"
    assert client.get("/api/claims").json()[0]["outcome"] == outcome
    assert client.post(f"{CLAIM}/payment", json={"amount_cents": 1}).status_code == 409


def test_handlers_and_operation_contract(client):
    handlers = client.get("/api/handlers").json()
    assert [handler["handler_id"] for handler in handlers] == [
        "HND-01",
        "HND-02",
        "HND-03",
    ]
    assert client.post(f"{CLAIM}/payment", json={}).status_code == 422
    assert client.post(f"{CLAIM}/start", json={}).status_code == 422
    assert client.post("/api/claims/missing/start", json=THREAD).status_code == 404
    contract = client.get("/openapi.json").json()
    operations = [
        operation for path in contract["paths"].values() for operation in path.values()
    ]
    assert len({operation["operationId"] for operation in operations}) == len(
        operations
    )
    for operation in operations:
        assert operation["description"]
        assert all(
            parameter["required"] for parameter in operation.get("parameters", [])
        )
        if "requestBody" in operation:
            assert operation["requestBody"]["required"]
            model_ref = operation["requestBody"]["content"]["application/json"][
                "schema"
            ]["$ref"]
            model = contract["components"]["schemas"][model_ref.split("/")[-1]]
            assert set(model["required"]) == set(model["properties"])


def test_migrates_existing_phase_one_database(tmp_path):
    store = Store(tmp_path / "old.sqlite3")
    store.initialize()
    with store.connect(write=True) as connection:
        connection.execute("ALTER TABLE claims DROP COLUMN active_thread_id")
    store.initialize()
    with store.connect() as connection:
        assert (
            connection.execute(
                "SELECT active_thread_id FROM claims WHERE claim_id = 'CLM-1001'"
            ).fetchone()[0]
            is None
        )
