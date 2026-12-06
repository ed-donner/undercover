import os

from fastapi.testclient import TestClient

from backend import db
from backend.main import app


def test_seed_counts():
    assert db.seed() == {"claims": 25, "policies": 50, "customers": 49, "handlers": 3}


def test_startup_seeds_a_missing_database(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "fresh.db"))
    with TestClient(app) as client:
        assert len(client.get("/api/claims").json()) == 25
    assert os.path.exists(tmp_path / "fresh.db")


def test_list_claims(client):
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert [c["claim_id"] for c in claims] == sorted(c["claim_id"] for c in claims)
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "status": "waiting",
    }


def test_get_claim(client):
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["claim"]["status"] == "waiting"
    assert detail["claim"]["story"].startswith("My flight home from Rome")
    assert len(detail["claim"]["items"]) == 3
    assert detail["claim"]["documents"]
    assert detail["policy"]["policy_id"] == "POL-2001"
    assert detail["plan"]["name"] == "UnderCover Premium"
    assert detail["plan"]["trip_delay_max"] == 800.0
    assert detail["plan"]["deductible_applies_to"] == ["baggage", "emergency_medical"]
    assert detail["add_ons"] == []
    assert detail["customer"]["name"] == "Maya Patel"
    assert [c["claim_id"] for c in detail["customer"]["previous_claims"]] == [
        "CLM-0412"
    ]
    for private in ("email", "phone", "address", "date_of_birth"):
        assert private not in detail["customer"]
    assert detail["decision"] is None
    assert detail["payment"] is None
    assert detail["steps"] == []


def test_get_claim_with_add_ons(client):
    claims = client.get("/api/claims").json()
    details = [client.get(f"/api/claims/{c['claim_id']}").json() for c in claims]
    with_add_ons = [d for d in details if d["policy"]["add_ons"]]
    assert with_add_ons
    for detail in with_add_ons:
        assert [a["add_on"] for a in detail["add_ons"]] == detail["policy"]["add_ons"]


def test_unknown_claim(client):
    response = client.get("/api/claims/CLM-9999")
    assert response.status_code == 404
    assert response.json() == {"detail": "There is no claim CLM-9999"}


def test_policy_wording(client):
    text = client.get("/api/policy-wording").json()["text"]
    assert text.startswith("# UnderCover Travel Insurance: Policy Wording")


def test_instructions(client):
    text = client.get("/api/instructions").json()["text"]
    assert text == db.INSTRUCTIONS.read_text(encoding="utf-8")


def test_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]
    assert "email" not in handlers[0]
