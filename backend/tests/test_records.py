import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import seed
from backend.main import app


def count(database: Path, table: str) -> int:
    with sqlite3.connect(database) as db:
        return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # noqa: S608


def test_seed_loads_the_records(database: Path, capsys: pytest.CaptureFixture[str]):
    seed.main()
    assert str(database) in capsys.readouterr().out
    assert count(database, "claims") == 25
    assert count(database, "policies") == 50
    assert count(database, "customers") == 49
    assert count(database, "plans") == 3
    assert count(database, "handlers") == 3
    with sqlite3.connect(database) as db:
        statuses = {row[0] for row in db.execute("SELECT status FROM claims")}
    assert statuses == {"waiting"}


def test_seed_resets_the_database(database: Path):
    seed.main()
    seed.main()
    assert count(database, "claims") == 25


def test_seed_never_reads_the_evaluation_sets(monkeypatch: pytest.MonkeyPatch):
    read: list[Path] = []
    original = Path.read_text

    def spy(self: Path, *args: object, **kwargs: object) -> str:
        read.append(self)
        return original(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", spy)
    seed.main()
    assert read
    assert all(path.parent.name == "data" for path in read)
    assert not any(part in {"evals", "security"} for p in read for part in p.parts)


def test_list_claims(client: TestClient):
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "status": "waiting",
        "decision": None,
        "payout": None,
        "paid": False,
        "failures": 0,
    }


def test_get_claim(client: TestClient):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["sign_off"] is None


def test_get_policy(client: TestClient):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["deductible"] == 50.0
    assert policy["plan_details"]["deductible_applies_to"] == [
        "baggage",
        "emergency_medical",
    ]
    assert policy["add_on_details"] == []


def test_get_policy_with_add_ons(client: TestClient):
    claims = [
        client.get(f"/api/claims/{c['claim_id']}").json()
        for c in client.get("/api/claims").json()
    ]
    policies = [client.get(f"/api/policies/{c['policy_id']}").json() for c in claims]
    with_add_ons = [p for p in policies if p["add_ons"]]
    assert with_add_ons
    for policy in with_add_ons:
        names = [a["add_on"] for a in policy["add_on_details"]]
        assert names == policy["add_ons"]


def test_get_customer_and_history(client: TestClient):
    customer = client.get("/api/customers/CUS-3001").json()
    assert customer["email"] == "maya.patel@example.com"
    history = client.get("/api/customers/CUS-3001/history").json()
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    assert "email" not in history
    assert "phone" not in history
    assert "address" not in history


def test_get_policy_wording(client: TestClient):
    wording = client.get("/api/policy-wording").json()
    assert wording["text"].startswith("# UnderCover Travel Insurance: Policy Wording")
    assert wording["version"] == "2026.1"


def test_list_handlers(client: TestClient):
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]


@pytest.mark.parametrize(
    "path",
    [
        "/api/claims/CLM-9999",
        "/api/policies/POL-9999",
        "/api/customers/CUS-9999",
        "/api/customers/CUS-9999/history",
    ],
)
def test_unknown_ids_are_not_found(client: TestClient, path: str):
    assert client.get(path).status_code == 404


def test_every_operation_is_well_described():
    schema = app.openapi()
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            name = f"{method.upper()} {path}"
            assert operation.get("operationId"), name
            assert operation.get("description"), name
            assert "\n" not in operation["description"].strip(), name
            for parameter in operation.get("parameters", []):
                assert parameter["required"], name
    for name, model in schema["components"]["schemas"].items():
        if "ValidationError" not in name:
            assert set(model["properties"]) == set(model.get("required", [])), name
