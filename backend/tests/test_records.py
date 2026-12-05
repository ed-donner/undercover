import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import db, seed
from backend.main import app

client = TestClient(app)


def test_seed_counts(capsys):
    seed.main()
    assert "Loaded 25 claims, 50 policies, 49 customers and 3 handlers" in (
        capsys.readouterr().out
    )


def test_list_claims():
    claims = client.get("/api/claims").json()
    assert [claim["claim_id"] for claim in claims] == [
        f"CLM-{number}" for number in range(1001, 1026)
    ]
    assert {claim["status"] for claim in claims} == {"waiting"}
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "status": "waiting",
        "decision": None,
        "payout": None,
    }


def test_get_claim():
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420.0
    assert claim["decision"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_get_policy():
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"]["name"] == "UnderCover Premium"
    assert policy["plan"]["deductible"] == 50.0
    assert policy["plan"]["trip_delay_max"] == 800.0
    assert policy["plan"]["deductible_applies_to"] == ["baggage", "emergency_medical"]
    assert policy["add_ons"] == []


def test_policy_with_electronics_plus():
    add_ons = client.get("/api/policies/POL-2009").json()["add_ons"]
    electronics = next(a for a in add_ons if a["add_on"] == "electronics_plus")
    assert electronics["name"] == "Electronics Plus"
    assert electronics["electronics_per_item_limit"] == 1200.0


def test_customer_history_has_no_personal_details():
    history = client.get("/api/customers/CUS-3001/history").json()
    assert history["name"] == "Maya Patel"
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    for field in ("email", "phone", "address", "date_of_birth"):
        assert field not in history


def test_policy_wording():
    text = client.get("/api/policy-wording").json()["text"]
    assert text.startswith("# UnderCover Travel Insurance: Policy Wording")


def test_instructions():
    assert client.get("/api/instructions").json()["text"].startswith("# ")


def test_handlers():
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
        "/api/customers/CUS-9999/history",
    ],
)
def test_unknown_records(path):
    assert client.get(path).status_code == 404


def test_no_evals_or_security_data():
    with db.connect() as connection:
        ids = {row[0] for row in connection.execute("SELECT claim_id FROM claims")}
    assert "CLM-1901" not in ids
    assert not any(
        "evals" in name or "security" in name or "manual" in name or "knowledge" in name
        for name in seed.SOURCE_FILES
    )


def test_startup_seeds_an_empty_database(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "empty.db"))
    assert not db.is_seeded()
    with TestClient(app) as started:
        assert len(started.get("/api/claims").json()) == 25
    assert db.is_seeded()


def test_operations_have_ids_and_no_optional_inputs():
    schema = client.get("/openapi.json").json()
    for path in schema["paths"].values():
        for operation in path.values():
            assert operation["operationId"]
            assert operation["description"]
            for parameter in operation.get("parameters", []):
                assert parameter["required"]
    for name, model in schema["components"]["schemas"].items():
        if name.startswith("New"):
            assert set(model["required"]) == set(model["properties"])


def test_database_file_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "other.db"))
    assert db.path() == str(tmp_path / "other.db")
    with pytest.raises(sqlite3.OperationalError), db.connect() as connection:
        connection.execute("SELECT * FROM claims")
