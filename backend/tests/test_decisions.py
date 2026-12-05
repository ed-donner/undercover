import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def start(claim_id):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(claim_id, decision="approve", payout=420.0):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "The delay is covered.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def pay(claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payments", json={"amount": amount})


def sign_off(claim_id, handler_id="HND-01"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def approved_over_limit():
    start("CLM-1002")
    decide("CLM-1002", payout=1150.0)


def test_start_claim():
    assert start("CLM-1001").json()["status"] == "in_progress"
    response = start("CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 is in_progress, not waiting"


def test_start_unknown_claim():
    assert start("CLM-9999").status_code == 404


def test_steps_in_order():
    for number, kind in enumerate(["message", "tool_call", "tool_result"]):
        response = client.post(
            "/api/claims/CLM-1001/steps", json={"kind": kind, "text": f"step {number}"}
        )
        assert response.json()["kind"] == kind
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [step["text"] for step in steps] == ["step 0", "step 1", "step 2"]
    assert client.get("/api/claims/CLM-1002/steps").json() == []


def test_step_kind_is_checked():
    response = client.post(
        "/api/claims/CLM-1001/steps", json={"kind": "thought", "text": "hmm"}
    )
    assert response.status_code == 422


def test_approve_under_limit_is_decided():
    start("CLM-1001")
    claim = decide("CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420.0
    assert claim["decision"]["policy_section"] == "Section 3, Trip Delay"
    listed = client.get("/api/claims").json()[0]
    assert (listed["decision"], listed["payout"]) == ("approve", 420.0)


def test_approve_over_limit_waits_for_signoff():
    start("CLM-1002")
    assert decide("CLM-1002", payout=1150.0).json()["status"] == "waiting_for_signoff"


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_or_refer_is_decided(decision):
    start("CLM-1001")
    claim = decide("CLM-1001", decision, 0).json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 0


def test_decision_needs_claim_in_progress():
    assert decide("CLM-1001").status_code == 409


@pytest.mark.parametrize(("decision", "payout"), [("decline", 50.0), ("approve", 0)])
def test_payout_must_match_decision(decision, payout):
    start("CLM-1001")
    assert decide("CLM-1001", decision, payout).status_code == 422


def test_pay_once():
    start("CLM-1001")
    decide("CLM-1001")
    paid = pay("CLM-1001", 420.0).json()
    assert paid["payment"]["amount"] == 420.0
    assert paid["status"] == "decided"
    response = pay("CLM-1001", 420.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 is already paid ($420.00)"


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_no_payment_unless_approved(decision):
    start("CLM-1001")
    decide("CLM-1001", decision, 0)
    assert pay("CLM-1001", 420.0).status_code == 409


def test_payment_must_match_payout():
    start("CLM-1001")
    decide("CLM-1001")
    response = pay("CLM-1001", 400.0)
    assert response.status_code == 409
    assert "is $420.00, not $400.00" in response.json()["detail"]


def test_payment_over_limit_blocked_until_signoff():
    approved_over_limit()
    response = pay("CLM-1002", 1150.0)
    assert response.status_code == 403
    assert "needs a handler's sign-off" in response.json()["detail"]
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["payment"] is None
    assert claim["status"] == "waiting_for_signoff"


def test_sign_off_pays():
    approved_over_limit()
    claim = sign_off("CLM-1002").json()
    assert claim["status"] == "decided"
    assert claim["sign_off"]["handler_id"] == "HND-01"
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert claim["payment"]["amount"] == 1150.0
    assert pay("CLM-1002", 1150.0).status_code == 409


def test_sign_off_needs_claim_waiting_for_signoff():
    start("CLM-1001")
    decide("CLM-1001")
    assert sign_off("CLM-1001").status_code == 409


def test_sign_off_by_unknown_handler():
    approved_over_limit()
    response = sign_off("CLM-1002", "HND-99")
    assert response.status_code == 404
    assert client.get("/api/claims/CLM-1002").json()["status"] == (
        "waiting_for_signoff"
    )
