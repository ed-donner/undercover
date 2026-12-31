"""Shared backend test helpers for complete section-14 decisions."""

from fastapi.testclient import TestClient


def calculate_matching_payout(client: TestClient, claim_id: str, payout: float) -> dict:
    """Record a real current-attempt calculation that yields the requested payout."""
    claim = client.get(f"/api/claims/{claim_id}").json()
    deductible = claim["plan"]["deductible"]
    response = client.post(
        f"/api/claims/{claim_id}/payout",
        json={
            "benefit": "emergency_medical",
            "lines": [
                {
                    "description": "Test eligible expense",
                    "amount": payout + deductible,
                    "kind": "expense",
                }
            ],
            "paid_by_others": 0,
        },
    )
    assert response.status_code == 200
    assert response.json()["payout"] == payout
    return response.json()


def submit_decision(
    client: TestClient,
    claim_id: str,
    decision: str,
    payout: float,
) -> dict:
    """Record a matching approval calculation, then submit the complete decision."""
    if decision == "approve":
        calculate_matching_payout(client, claim_id, payout)
    response = client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "section": "Policy wording section 3",
            "reason": "Section 3 covers the expense. The record supports the amount.",
            "decided_by": "Backend test helper",
        },
    )
    assert response.status_code == 200
    return response.json()
