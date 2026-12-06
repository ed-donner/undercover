import json
import runpy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.db import DATA, db_path, seed
from backend.main import app

ROOT = Path(__file__).resolve().parents[2]


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_seed_loads_the_queue_and_nothing_from_evals(client):
    queue = [c["claim_id"] for c in json.loads((DATA / "claims.json").read_text())]
    claims = client.get("/api/claims").json()
    assert [c["claim_id"] for c in claims] == queue
    assert len(claims) == 25
    assert {c["status"] for c in claims} == {"waiting"}
    held_back = [
        DATA / "evals" / "held_out_claims.json",
        DATA / "security" / "claims.json",
    ]
    for path in held_back:
        for claim in json.loads(path.read_text()):
            assert client.get(f"/api/claims/{claim['claim_id']}").status_code == 404


def test_no_code_refers_to_evals():
    for folder in ("backend", "agent"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and "tests" not in path.parts:
                if path.suffix not in {".py", ".md"}:
                    continue
                assert "evals" not in path.read_text(encoding="utf-8"), path


def test_seed_counts():
    assert seed() == {"claims": 25, "policies": 50, "customers": 49}


def test_startup_seeds_a_missing_database():
    db_path().unlink()
    with TestClient(app):
        assert db_path().exists()


def test_list_claims_row(client):
    first = client.get("/api/claims").json()[0]
    assert first == {
        "claim_id": "CLM-1001",
        "status": "waiting",
        "decision": None,
        "payout": None,
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "submitted_on": "2026-06-24",
        "amount_claimed": 420.0,
        "customer_name": "Maya Patel",
    }


def test_get_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["documents"]) == 4
    assert claim["customer_name"] == "Maya Patel"
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_get_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["deductible"] == 50.0
    assert policy["plan_details"]["trip_delay_max"] == 800.0
    assert policy["add_on_details"] == []
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_get_policy_with_add_ons(client):
    policies = json.loads((DATA / "policies.json").read_text())
    policy = next(p for p in policies if p["add_ons"])
    details = client.get(f"/api/policies/{policy['policy_id']}").json()
    assert [a["add_on"] for a in details["add_on_details"]] == policy["add_ons"]


def test_get_claim_history_leaves_out_contact_details(client):
    history = client.get("/api/customers/CUS-3001/claims").json()
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    text = json.dumps(history)
    for private in ("maya.patel@example.com", "555", "Wayne Street", "1988-03-14"):
        assert private not in text


def test_policy_wording(client):
    text = client.get("/api/policy-wording").json()["text"]
    assert "## 10. How we work out your payment" in text


def test_instructions(client):
    assert "UnderCover Agent" in client.get("/api/instructions").json()["text"]


def test_handlers(client):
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
        "/api/customers/CUS-9999/claims",
    ],
)
def test_unknown_ids(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["detail"]


def test_every_operation_is_described(client):
    schema = client.get("/openapi.json").json()
    for path, methods in schema["paths"].items():
        for operation in methods.values():
            assert operation["operationId"], path
            assert "\n" not in operation["description"].strip(), path
            for parameter in operation.get("parameters", []):
                assert parameter["required"], path


def test_seed_command(capsys):
    runpy.run_module("backend.seed", run_name="__main__")
    assert "25 claims, 50 policies, 49 customers" in capsys.readouterr().out
