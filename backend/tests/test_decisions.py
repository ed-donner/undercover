from contextlib import closing

import pytest

from backend import db

SIGN_OFF_NEEDED = (
    "A payout over $1,000.00 needs a handler's sign-off before it can be paid"
)


def start(client, claim_id):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(client, claim_id, decision, payout):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "The reason for the decision.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def pay(client, claim_id, amount):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, claim_id, handler_id):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def approved(client, claim_id, payout):
    start(client, claim_id)
    return decide(client, claim_id, "approve", payout).json()


def test_start_moves_a_waiting_claim_to_in_progress(client):
    response = start(client, "CLM-1001")
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"


def test_start_accepts_a_claim_already_in_progress(client):
    start(client, "CLM-1001")
    assert start(client, "CLM-1001").status_code == 200


def test_start_refuses_a_decided_claim(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "decline", 0)
    response = start(client, "CLM-1001")
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 is decided and can't be started"


def test_a_claim_must_be_started_before_it_is_decided(client):
    assert decide(client, "CLM-1001", "decline", 0).status_code == 409


def test_a_claim_is_decided_only_once(client):
    start(client, "CLM-1001")
    decide(client, "CLM-1001", "refer", 0)
    assert decide(client, "CLM-1001", "decline", 0).status_code == 409


def test_a_decline_is_decided(client):
    start(client, "CLM-1001")
    claim = decide(client, "CLM-1001", "decline", 0).json()
    assert claim["status"] == "decided"
    assert claim["decision"] == "decline"
    assert claim["reason"] == "The reason for the decision."
    assert claim["policy_section"] == "Section 3, Trip Delay"
    assert claim["decided_at"]


@pytest.mark.parametrize(
    ("decision", "payout"), [("decline", 50), ("refer", 10), ("approve", 0)]
)
def test_the_payout_must_match_the_decision(client, decision, payout):
    start(client, "CLM-1001")
    assert decide(client, "CLM-1001", decision, payout).status_code == 422


def test_an_approval_within_the_limit_is_decided_and_paid(client):
    claim = approved(client, "CLM-1001", 420.0)
    assert claim["status"] == "decided"
    assert claim["paid_amount"] is None
    paid = pay(client, "CLM-1001", 420.0).json()
    assert paid["paid_amount"] == 420.0
    assert paid["paid_at"]


def test_an_approval_over_the_limit_waits_and_its_payment_is_blocked(client):
    claim = approved(client, "CLM-1002", 1500.0)
    assert claim["status"] == "waiting_for_sign_off"
    response = pay(client, "CLM-1002", 1500.0)
    assert response.status_code == 403
    assert response.json()["detail"] == SIGN_OFF_NEEDED
    after = client.get("/api/claims/CLM-1002").json()
    assert after == claim


def test_an_approval_of_exactly_the_limit_goes_straight_through(client):
    assert approved(client, "CLM-1002", 1000.0)["status"] == "decided"
    assert pay(client, "CLM-1002", 1000.0).json()["paid_amount"] == 1000.0


def test_payouts_are_rounded_to_cents(client):
    assert approved(client, "CLM-1001", 420.004)["payout"] == 420.0


def test_only_the_approved_payout_can_be_paid(client):
    approved(client, "CLM-1002", 1500.0)
    response = pay(client, "CLM-1002", 750.0)
    assert response.status_code == 409
    assert (
        response.json()["detail"]
        == "The amount must be the approved payout of $1,500.00"
    )


def test_a_claim_is_paid_only_once(client):
    approved(client, "CLM-1001", 420.0)
    pay(client, "CLM-1001", 420.0)
    response = pay(client, "CLM-1001", 420.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 has already been paid"


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_a_claim_that_is_not_approved_cannot_be_paid(client, decision):
    start(client, "CLM-1001")
    decide(client, "CLM-1001", decision, 0)
    assert pay(client, "CLM-1001", 420.0).status_code == 409


def test_an_unstarted_claim_cannot_be_paid(client):
    assert pay(client, "CLM-1001", 420.0).status_code == 409


def test_a_sign_off_pays_the_claim(client):
    approved(client, "CLM-1002", 1500.0)
    claim = sign_off(client, "CLM-1002", "HND-01").json()
    assert claim["status"] == "decided"
    assert claim["signed_off_by"] == "HND-01"
    assert claim["signed_off_at"]
    assert claim["paid_amount"] == 1500.0
    assert pay(client, "CLM-1002", 1500.0).status_code == 409


def test_a_sign_off_needs_a_known_handler(client):
    approved(client, "CLM-1002", 1500.0)
    response = sign_off(client, "CLM-1002", "HND-99")
    assert response.status_code == 404
    assert response.json()["detail"] == "No handler HND-99"


def test_a_sign_off_needs_a_claim_waiting_for_one(client):
    approved(client, "CLM-1001", 420.0)
    assert sign_off(client, "CLM-1001", "HND-01").status_code == 409


def test_a_sign_off_needs_a_handler_who_may_approve_over_the_limit(client):
    approved(client, "CLM-1002", 1500.0)
    with closing(db.connect()) as connection, connection:
        connection.execute(
            """UPDATE handlers SET record = json_set(record,
            '$.can_approve_over_limit', json('false')) WHERE handler_id = 'HND-03'"""
        )
    response = sign_off(client, "CLM-1002", "HND-03")
    assert response.status_code == 403
    assert client.get("/api/claims/CLM-1002").json()["paid_amount"] is None


def test_steps_come_back_in_order(client):
    for n in range(3):
        client.post(
            "/api/claims/CLM-1001/steps",
            json={
                "thread_id": "thread-1",
                "kind": "tool_call",
                "title": f"step {n}",
                "detail": "{}",
            },
        )
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["title"] for s in steps] == ["step 0", "step 1", "step 2"]
    assert set(steps[0]) == {
        "step_id",
        "claim_id",
        "thread_id",
        "kind",
        "title",
        "detail",
        "created_at",
    }
    assert "steps" not in client.get("/api/claims/CLM-1001").json()


def test_steps_need_a_known_claim(client):
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404
