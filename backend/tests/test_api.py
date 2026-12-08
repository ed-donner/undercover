from fastapi.testclient import TestClient

from backend.main import app
from backend.seed import ensure_database

client = TestClient(app)


def test_list_claims_seeded_in_queue_order():
    ensure_database()
    response = client.get("/api/claims")
    assert response.status_code == 200
    claims = response.json()
    assert len(claims) == 25
    assert claims[0]["claim_id"] == "CLM-1001"
    assert all(claim["status"] == "waiting" for claim in claims)
    assert all(claim["claim_id"] != "CLM-1901" for claim in claims)


def test_get_claim_detail():
    response = client.get("/api/claims/CLM-1001")
    assert response.status_code == 200
    data = response.json()
    assert data["claim_id"] == "CLM-1001"
    assert len(data["items"]) == 3
    assert len(data["documents"]) == 4
    assert data["policy"]["policy_id"] == "POL-2001"
    assert data["policy"]["plan_details"]["plan"] == "premium"
    assert data["customer"]["customer_id"] == "CUS-3001"
    assert len(data["customer"]["previous_claims"]) == 1
    assert data["steps"] == []


def test_get_policy_and_customer():
    policy_res = client.get("/api/policies/POL-2002")
    assert policy_res.status_code == 200
    assert policy_res.json()["plan_details"]["deductible"] == 50.0

    customer_res = client.get("/api/customers/CUS-3002")
    assert customer_res.status_code == 200
    assert customer_res.json()["name"] == "Tom Becker"


def test_missing_ids_return_404():
    assert client.get("/api/claims/CLM-9999").status_code == 404
    assert client.get("/api/policies/POL-9999").status_code == 404
    assert client.get("/api/customers/CUS-9999").status_code == 404


def test_policy_wording_instructions_and_handlers():
    wording = client.get("/api/policy-wording")
    assert wording.status_code == 200
    assert wording.json()["version"] == "2026.1"
    assert "Trip Cancellation" in wording.json()["content"]

    instructions = client.get("/api/agent/instructions")
    assert instructions.status_code == 200
    assert instructions.json()["payout_approval_limit"] == 1000.0
    assert "UnderCover Agent" in instructions.json()["instructions"]

    handlers = client.get("/api/handlers")
    assert handlers.status_code == 200
    assert len(handlers.json()) == 3
    assert handlers.json()[0]["handler_id"] == "HND-01"
