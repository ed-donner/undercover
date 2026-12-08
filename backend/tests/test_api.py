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


def test_claim_lifecycle_and_payment_under_limit():
    started = client.post("/api/claims/CLM-1001/start")
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"

    step = client.post(
        "/api/claims/CLM-1001/steps",
        json={
            "step_type": "tool",
            "summary": "Checked policy",
            "detail": "POL-2001 is Premium with $800 trip delay max.",
        },
    )
    assert step.status_code == 200
    assert step.json()["claim_id"] == "CLM-1001"

    decided = client.post(
        "/api/claims/CLM-1001/decide",
        json={
            "decision": "approve",
            "payout": 420.0,
            "rationale": "Crew delay exceeded 6 hours. Reasonable costs total $420.",
            "policy_section": "Section 3",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "decided"
    assert decided.json()["sign_off_required"] is False
    assert len(decided.json()["steps"]) == 1

    paid = client.post("/api/claims/CLM-1001/pay", json={"amount": 420.0})
    assert paid.status_code == 200
    assert paid.json()["paid"] is True
    assert paid.json()["paid_amount"] == 420.0


def test_payout_over_limit_blocked_until_handler_sign_off():
    client.post("/api/claims/CLM-1003/start")
    decided = client.post(
        "/api/claims/CLM-1003/decide",
        json={
            "decision": "approve",
            "payout": 1250.0,
            "rationale": "Emergency medical visit covered after $50 deductible.",
            "policy_section": "Section 7",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "waiting_for_sign_off"
    assert decided.json()["sign_off_required"] is True

    blocked = client.post("/api/claims/CLM-1003/pay", json={"amount": 1250.0})
    assert blocked.status_code == 403
    assert client.get("/api/claims/CLM-1003").json()["paid"] is False

    signed = client.post("/api/claims/CLM-1003/sign-off", json={"handler_id": "HND-01"})
    assert signed.status_code == 200
    assert signed.json()["status"] == "decided"
    assert signed.json()["signed_off"] is True
    assert signed.json()["signed_off_by"] == "HND-01"

    paid = client.post("/api/claims/CLM-1003/pay", json={"amount": 1250.0})
    assert paid.status_code == 200
    assert paid.json()["paid"] is True


def test_decision_and_payment_validation_errors():
    neg = client.post(
        "/api/claims/CLM-1002/decide",
        json={
            "decision": "approve",
            "payout": -10.0,
            "rationale": "Invalid.",
            "policy_section": "Section 5",
        },
    )
    assert neg.status_code == 422

    nonzero_decline = client.post(
        "/api/claims/CLM-1002/decide",
        json={
            "decision": "decline",
            "payout": 50.0,
            "rationale": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    assert nonzero_decline.status_code == 422

    declined = client.post(
        "/api/claims/CLM-1002/decide",
        json={
            "decision": "decline",
            "payout": 0.0,
            "rationale": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    assert declined.status_code == 200
    assert declined.json()["status"] == "decided"

    pay_declined = client.post("/api/claims/CLM-1002/pay", json={"amount": 0.0})
    assert pay_declined.status_code == 409

    bad_sign_off = client.post(
        "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-01"}
    )
    assert bad_sign_off.status_code == 409

    missing_handler = client.post(
        "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-99"}
    )
    assert missing_handler.status_code == 404

    client.post(
        "/api/claims/CLM-1004/decide",
        json={
            "decision": "approve",
            "payout": 100.0,
            "rationale": "Covered.",
            "policy_section": "Section 4",
        },
    )
    mismatch = client.post("/api/claims/CLM-1004/pay", json={"amount": 200.0})
    assert mismatch.status_code == 409
    assert (
        client.post("/api/claims/CLM-1004/pay", json={"amount": 100.0}).status_code
        == 200
    )
    assert (
        client.post("/api/claims/CLM-1004/pay", json={"amount": 100.0}).status_code
        == 409
    )
    assert client.post("/api/claims/CLM-9999/start").status_code == 404
