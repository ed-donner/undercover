"""Tests for holding a payment the Gateway refuses."""

import json

import pytest
from fastapi.testclient import TestClient

from backend import main

TEST_API_KEY = "test-undercover-api-key-for-agent-calls"
AUTH_HANDLER = {
    "handler_id": "HND-01",
    "name": "Dana Whitfield",
    "email": "dana.whitfield@undercover.example",
    "can_approve_over_limit": True,
}
client = TestClient(main.app, headers={"X-API-Key": TEST_API_KEY})


@pytest.fixture(autouse=True)
def reset_data(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_API_KEY)
    main.app.dependency_overrides[main.get_handler] = lambda: AUTH_HANDLER
    main.seed()
    yield
    main.app.dependency_overrides.clear()


def raise_approval_limit(limit: float) -> None:
    row = main.DB.execute(
        "SELECT payload FROM improvement_settings WHERE id = 1"
    ).fetchone()
    assert row is not None
    settings = json.loads(row["payload"])
    settings["approval_limit"] = limit
    main.DB.execute(
        "UPDATE improvement_settings SET payload = ? WHERE id = 1",
        (json.dumps(settings),),
    )
    main.DB.commit()


def approve(claim_id: str, payout: float) -> None:
    assert client.post(f"/api/claims/{claim_id}/start").status_code == 200
    response = client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "approve",
            "payout": payout,
            "reason": "Section 3 covers the loss. The receipts support the amount.",
        },
    )
    assert response.status_code == 200


def test_gateway_refusal_holds_only_an_approved_unpaid_claim_in_progress():
    assert (
        client.post(
            "/api/claims/CLM-1001/gateway-refusal", json={"reason": "Denied"}
        ).status_code
        == 409
    )

    raise_approval_limit(2000)
    approve("CLM-1001", 1500)
    claim = client.post(
        "/api/claims/CLM-1001/gateway-refusal",
        json={"reason": "Policy denied payment above $1,000."},
    )
    assert claim.status_code == 200
    assert claim.json()["status"] == "waiting_for_signoff"
    assert claim.json()["decision"]["gateway_refusal"] == (
        "Policy denied payment above $1,000."
    )

    paid = client.post("/api/claims/CLM-1001/signoff")
    assert paid.status_code == 200
    assert paid.json()["paid_amount"] == 1500
    assert paid.json()["paid_by"] == AUTH_HANDLER["name"]

    repeated = client.post(
        "/api/claims/CLM-1001/gateway-refusal", json={"reason": "Denied"}
    )
    assert repeated.status_code == 409
    assert repeated.json()["detail"] == "The claim has already been paid"


def test_gateway_refusal_rejects_nonapprovals_and_missing_reason():
    assert (
        client.post(
            "/api/claims/CLM-1001/gateway-refusal", json={"reason": ""}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/claims/CLM-9999/gateway-refusal", json={"reason": "Denied"}
        ).status_code
        == 404
    )

    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "refer",
            "payout": 0,
            "reason": "Section 5 needs review. A handler should confirm coverage.",
        },
    )
    assert response.status_code == 200
    held = client.post(
        "/api/claims/CLM-1001/gateway-refusal", json={"reason": "Denied"}
    )
    assert held.status_code == 409
    assert held.json()["detail"] == "Only an approved claim can be held"


def test_gateway_refusal_operation_requires_the_agent_key():
    response = client.post(
        "/api/claims/CLM-1001/gateway-refusal",
        json={"reason": "Denied"},
        headers={"X-API-Key": ""},
    )
    assert response.status_code == 401
