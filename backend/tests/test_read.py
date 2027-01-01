import json
import runpy

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)


def test_seed_command(capsys):
    runpy.run_module("backend.seed", run_name="__main__")
    assert "Seeded 25 claims" in capsys.readouterr().out
    assert db.path().exists()


def test_list_claims_in_queue_order():
    claims = client.get("/api/claims").json()
    assert [c["claim_id"] for c in claims] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["state"] for c in claims} == {"waiting"}
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "claim_type": "trip_delay",
        "submitted_on": "2026-06-24",
        "amount_claimed": 420.0,
        "state": "waiting",
        "decision": None,
        "payout": None,
    }


def test_get_claim():
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["state"] == "waiting"
    assert claim["decision"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_unknown_claims_are_not_found():
    assert client.get("/api/claims/CLM-9999").status_code == 404
    assert client.get("/api/claims/CLM-1901").status_code == 404
    assert client.get("/api/claims/CLM-9999/policy").status_code == 404
    assert client.get("/api/claims/CLM-9999/customer").status_code == 404


def test_get_policy():
    policy = client.get("/api/claims/CLM-1009/policy").json()
    assert policy["plan"]["name"] == "UnderCover Premium"
    assert policy["plan"]["deductible"] == 50.0
    assert policy["plan"]["per_item_limit"] == 300.0
    assert policy["add_ons"] == [
        {
            "add_on": "electronics_plus",
            "name": "Electronics Plus",
            "effect": "Raises the per-item limit for electronics to the amount below.",
            "electronics_per_item_limit": 1200.0,
        }
    ]
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_get_customer():
    customer = client.get("/api/claims/CLM-1001/customer").json()
    assert customer["name"] == "Maya Patel"
    assert [c["claim_id"] for c in customer["previous_claims"]] == ["CLM-0412"]


def test_policy_wording_and_instructions():
    wording = client.get("/api/policy-wording").json()["text"]
    assert wording == (db.DATA / "policy_wording.md").read_text(encoding="utf-8")
    instructions = client.get("/api/instructions").json()["text"]
    assert instructions == db.INSTRUCTIONS.read_text(encoding="utf-8")


def test_list_handlers():
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]


def test_seed_never_reads_the_answer_key():
    for file in db.SEED_FILES.values():
        assert file.parent == db.DATA
    assert db.POLICY_WORDING.parent == db.DATA


def test_no_response_carries_the_answer_key():
    responses = [client.get("/api/claims").json()]
    for claim in responses[0]:
        for path in ("", "/policy", "/customer"):
            responses.append(
                client.get(f"/api/claims/{claim['claim_id']}{path}").json()
            )
    assert not keys(responses) & {"failure_class", "difficulty", "needs", "tiny"}
    assert "CLM-1901" not in json.dumps(responses)


def keys(value):
    """Return every key in a JSON value, at any depth."""
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in keys(v)}
    return set()
