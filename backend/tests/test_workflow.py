import pytest

from backend import db

APPROVE = {"decision": "approve", "reason": "Covered.", "policy_section": "Section 3"}


def start(client, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(client, decision, payout, claim_id="CLM-1001"):
    body = {
        "decision": decision,
        "payout": payout,
        "reason": "Because.",
        "policy_section": "Section 3",
    }
    return client.post(f"/api/claims/{claim_id}/decision", json=body)


def pay(client, amount, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, handler_id="HND-01", claim_id="CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def detail(client, claim_id="CLM-1001"):
    return client.get(f"/api/claims/{claim_id}").json()


def test_start_claim(client):
    response = start(client)
    assert response.json() == {"claim_id": "CLM-1001", "status": "in_progress"}
    assert detail(client)["claim"]["status"] == "in_progress"


def test_restart_clears_steps(client):
    start(client)
    step = {"thread_id": "t1", "kind": "message", "name": "agent", "content": "Hi"}
    client.post("/api/claims/CLM-1001/steps", json=step)
    assert start(client).status_code == 200
    assert detail(client)["steps"] == []


def test_cannot_start_a_decided_claim(client):
    start(client)
    decide(client, "decline", 0)
    response = start(client)
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 is already decided"


def test_unknown_claim_is_404_everywhere(client):
    assert start(client, "CLM-9999").status_code == 404
    assert decide(client, "decline", 0, "CLM-9999").status_code == 404
    assert pay(client, 10, "CLM-9999").status_code == 404
    assert sign_off(client, claim_id="CLM-9999").status_code == 404


def test_steps_in_order(client):
    start(client)
    for content in ("first", "second"):
        step = {
            "thread_id": "t1",
            "kind": "tool_call",
            "name": "get_claim",
            "content": content,
        }
        response = client.post("/api/claims/CLM-1001/steps", json=step)
        assert response.status_code == 200
        assert response.json()["content"] == content
    steps = detail(client)["steps"]
    assert [s["content"] for s in steps] == ["first", "second"]
    assert steps[0]["thread_id"] == "t1"
    assert steps[0]["created_at"]


def test_no_steps_before_start(client):
    step = {"thread_id": "t1", "kind": "message", "name": "agent", "content": "Hi"}
    response = client.post("/api/claims/CLM-1001/steps", json=step)
    assert response.status_code == 409


def test_approve_under_the_limit_and_pay(client):
    start(client)
    assert decide(client, "approve", 420).json()["status"] == "decided"
    response = pay(client, 420)
    assert response.status_code == 200
    assert response.json()["amount"] == 420
    assert response.json()["signed_off_by"] is None
    claim = detail(client)
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420
    assert claim["decision"]["reason"] == "Because."
    assert claim["decision"]["policy_section"] == "Section 3"
    assert claim["payment"]["amount"] == 420


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_and_refer_are_decided_and_cannot_be_paid(client, decision):
    start(client)
    assert decide(client, decision, 0).json()["status"] == "decided"
    response = pay(client, 100)
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 has not been approved"
    assert detail(client)["payment"] is None


def test_cannot_pay_without_a_decision(client):
    start(client)
    assert pay(client, 100).status_code == 409


def test_approve_over_the_limit_needs_sign_off(client):
    start(client)
    assert decide(client, "approve", 1350).json()["status"] == "awaiting_sign_off"
    refused = pay(client, 1350)
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "A payout over $1,000.00 needs a handler's sign-off. "
        "The payment waits until a handler signs off."
    )
    assert detail(client)["payment"] is None
    signed = sign_off(client)
    assert signed.status_code == 200
    assert signed.json()["amount"] == 1350
    assert signed.json()["signed_off_by"] == {
        "handler_id": "HND-01",
        "name": "Dana Whitfield",
    }
    claim = detail(client)
    assert claim["claim"]["status"] == "decided"
    assert claim["payment"]["signed_off_by"]["name"] == "Dana Whitfield"
    assert pay(client, 1350).json()["detail"] == "Claim CLM-1001 has already been paid"


def test_exactly_the_limit_needs_no_sign_off(client):
    start(client)
    assert decide(client, "approve", 1000).json()["status"] == "decided"
    assert pay(client, 1000).status_code == 200


def test_a_cent_over_the_limit_needs_sign_off(client):
    start(client)
    assert decide(client, "approve", 1000.01).json()["status"] == "awaiting_sign_off"
    assert pay(client, 1000.01).status_code == 409


def test_cannot_pay_a_different_amount(client):
    start(client)
    decide(client, "approve", 420)
    response = pay(client, 900)
    assert response.status_code == 409
    assert response.json()["detail"] == "The approved payout is $420.00, not $900.00"
    assert detail(client)["payment"] is None


def test_cannot_pay_twice(client):
    start(client)
    decide(client, "approve", 420)
    pay(client, 420)
    assert pay(client, 420).status_code == 409


def test_cannot_split_an_over_limit_payout(client):
    start(client)
    decide(client, "approve", 1500)
    assert pay(client, 750).status_code == 409
    assert detail(client)["payment"] is None


def test_decision_needs_a_claim_in_progress(client):
    assert decide(client, "decline", 0).status_code == 409
    start(client)
    decide(client, "decline", 0)
    response = decide(client, "approve", 100)
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 is decided, not in_progress"


@pytest.mark.parametrize(
    ("decision", "payout"),
    [("approve", 0), ("decline", 50), ("refer", 10), ("maybe", 0), ("approve", -5)],
)
def test_invalid_decisions(client, decision, payout):
    start(client)
    assert decide(client, decision, payout).status_code == 422


def test_empty_reason_or_section(client):
    start(client)
    body = APPROVE | {"payout": 100, "reason": ""}
    assert client.post("/api/claims/CLM-1001/decision", json=body).status_code == 422
    body = APPROVE | {"payout": 100, "policy_section": ""}
    assert client.post("/api/claims/CLM-1001/decision", json=body).status_code == 422


def test_sign_off_by_unknown_handler(client):
    start(client)
    decide(client, "approve", 1350)
    response = sign_off(client, "HND-99")
    assert response.status_code == 404
    assert response.json()["detail"] == "There is no handler HND-99"


def test_sign_off_by_handler_who_cannot_approve(client):
    with db.connect() as conn:
        conn.execute(
            "UPDATE handlers SET data = json_set(data, '$.can_approve_over_limit', "
            "json('false')) WHERE handler_id = 'HND-03'"
        )
    start(client)
    decide(client, "approve", 1350)
    assert sign_off(client, "HND-03").status_code == 403


def test_sign_off_needs_a_claim_awaiting_sign_off(client):
    start(client)
    decide(client, "approve", 420)
    response = sign_off(client)
    assert response.status_code == 409
    assert response.json()["detail"] == "Claim CLM-1001 is not waiting for sign-off"
