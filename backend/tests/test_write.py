import pytest

from backend.db import connect


def start(client, claim_id="CLM-1003", thread_id="thread-1"):
    return client.post(f"/api/claims/{claim_id}/start", json={"thread_id": thread_id})


def decide(client, decision, payout, claim_id="CLM-1003"):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "The reason.",
            "policy_section": "Section 7. Emergency Medical",
        },
    )


def pay(client, amount, claim_id="CLM-1003"):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, handler_id="HND-01", claim_id="CLM-1003"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def detail(response, status_code):
    assert response.status_code == status_code
    return response.json()["detail"]


def test_start_moves_a_waiting_claim_to_in_progress(client):
    claim = start(client).json()
    assert claim["status"] == "in_progress"


def test_start_again_while_in_progress(client):
    start(client)
    assert start(client, thread_id="thread-2").json()["status"] == "in_progress"


@pytest.mark.parametrize(
    ("payout", "label"), [(3800, "waiting for sign-off"), (0, "decided")]
)
def test_start_refuses_a_finished_claim(client, payout, label):
    start(client)
    decide(client, "approve" if payout else "decline", payout)
    message = detail(start(client), 409)
    assert message == f"Claim CLM-1003 is {label}, so it can't be started."


def test_steps_of_the_latest_run(client):
    start(client)
    client.post("/api/claims/CLM-1003/steps", json={"kind": "action", "text": "One"})
    start(client, thread_id="thread-2")
    step = client.post(
        "/api/claims/CLM-1003/steps", json={"kind": "action", "text": "Two"}
    ).json()
    assert step["text"] == "Two"
    assert step["created_at"]
    steps = client.get("/api/claims/CLM-1003/steps").json()
    assert [s["text"] for s in steps] == ["Two"]


def test_steps_of_a_claim_not_started(client):
    assert client.get("/api/claims/CLM-1003/steps").json() == []
    response = client.post(
        "/api/claims/CLM-1003/steps", json={"kind": "action", "text": "One"}
    )
    assert detail(response, 409) == "Claim CLM-1003 hasn't been started."


def test_step_kind_must_be_known(client):
    start(client)
    response = client.post(
        "/api/claims/CLM-1003/steps", json={"kind": "guess", "text": "One"}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_or_refer_is_decided(client, decision):
    start(client)
    claim = decide(client, decision, 0).json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == decision
    assert claim["decision"]["reason"] == "The reason."
    assert claim["decision"]["policy_section"] == "Section 7. Emergency Medical"
    assert claim["payment"] is None


def test_decline_with_a_payout_is_refused(client):
    start(client)
    assert detail(decide(client, "decline", 10), 400) == (
        "A decline or a referral pays $0.00."
    )


def test_decision_needs_a_started_claim(client):
    assert detail(decide(client, "decline", 0), 409) == (
        "Claim CLM-1003 is waiting, so a decision can't be recorded."
    )


def test_negative_payout_is_refused(client):
    start(client)
    assert decide(client, "approve", -5).status_code == 422


def test_approve_with_no_payout_is_decided(client):
    start(client)
    assert decide(client, "approve", 0).json()["status"] == "decided"


def test_approve_under_the_limit_is_paid_and_decided(client):
    start(client)
    assert decide(client, "approve", 420).json()["status"] == "in_progress"
    claim = pay(client, 420).json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420
    assert claim["payment"]["paid_at"]
    assert claim["sign_off"] is None


def test_exactly_the_limit_needs_no_sign_off(client):
    start(client)
    assert decide(client, "approve", 1000).json()["status"] == "in_progress"
    assert pay(client, 1000.00).json()["status"] == "decided"


def test_payment_over_the_limit_is_blocked_until_sign_off(client):
    start(client)
    assert decide(client, "approve", 3800).json()["status"] == "awaiting_sign_off"
    message = detail(pay(client, 3800), 403)
    assert "needs a handler's sign-off" in message
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None

    claim = sign_off(client).json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 3800
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert detail(pay(client, 3800), 409) == "Claim CLM-1003 has already been paid."


def test_payment_of_the_wrong_amount_is_refused(client):
    start(client)
    decide(client, "approve", 420)
    assert detail(pay(client, 500), 400) == (
        "The payment must be the approved payout of $420.00."
    )


def test_second_payment_is_refused(client):
    start(client)
    decide(client, "approve", 420)
    pay(client, 420)
    assert detail(pay(client, 420), 409) == "Claim CLM-1003 has already been paid."


@pytest.mark.parametrize("decision", [None, "decline"])
def test_payment_needs_an_approval(client, decision):
    start(client)
    if decision:
        decide(client, decision, 0)
    assert detail(pay(client, 420), 409) == "Claim CLM-1003 has no approval to pay."


def test_sign_off_needs_a_claim_waiting_for_it(client):
    start(client)
    decide(client, "approve", 420)
    assert detail(sign_off(client), 409) == (
        "Claim CLM-1003 is in progress, so there is nothing to sign off."
    )


def test_sign_off_by_an_unknown_handler(client):
    start(client)
    decide(client, "approve", 3800)
    assert sign_off(client, "HND-99").status_code == 404


def test_sign_off_by_a_handler_without_authority(client):
    db = connect()
    with db:
        db.execute(
            "UPDATE handlers SET record = json_set(record,"
            " '$.can_approve_over_limit', json('false')) WHERE handler_id = 'HND-03'"
        )
    db.close()
    start(client)
    decide(client, "approve", 3800)
    assert detail(sign_off(client, "HND-03"), 403) == (
        "Priya Raman can't sign off this payout."
    )


def test_queue_shows_the_decision(client):
    start(client)
    decide(client, "approve", 3800)
    row = next(
        c for c in client.get("/api/claims").json() if c["claim_id"] == "CLM-1003"
    )
    assert row["status"] == "awaiting_sign_off"
    assert row["decision"] == "approve"
    assert row["payout"] == 3800
