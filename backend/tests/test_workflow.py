import pytest

CLAIM = "/api/claims/CLM-1001"


def start(client):
    run_id = client.post("/api/runs", json={"cap": 25}).json()["run_id"]
    return client.post(f"{CLAIM}/start", json={"run_id": run_id})


def decide(client, decision="approve", payout=420.0):
    start(client)
    return client.post(
        f"{CLAIM}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "Covered delay with receipts.",
            "policy_section": "3. Trip Delay",
        },
    )


def test_start_and_steps(client):
    assert start(client).json()["status"] == "in_progress"
    client.post(f"{CLAIM}/steps", json={"kind": "tool", "text": "get_claim"})
    client.post(f"{CLAIM}/steps", json={"kind": "model", "text": "Reading"})
    steps = client.get(f"{CLAIM}/steps").json()
    assert [s["text"] for s in steps] == ["get_claim", "Reading"]


def test_start_only_a_waiting_claim(client):
    start(client)
    assert start(client).status_code == 409


def test_steps_for_unknown_claim(client):
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_decision_needs_claim_in_progress(client):
    response = client.post(
        f"{CLAIM}/decision",
        json={"decision": "decline", "payout": 0, "reason": "r", "policy_section": "s"},
    )
    assert response.status_code == 409


def test_approve_within_limit_and_pay(client):
    claim = decide(client).json()
    assert claim["status"] == "decided"
    assert claim["paid_amount"] is None
    paid = client.post(f"{CLAIM}/pay", json={"amount": 420.0}).json()
    assert paid["paid_amount"] == 420.0
    assert paid["paid_at"]


def test_over_limit_waits_for_sign_off(client):
    assert decide(client, payout=1250.0).json()["status"] == "awaiting_signoff"
    response = client.post(f"{CLAIM}/pay", json={"amount": 1250.0})
    assert response.status_code == 409
    assert "sign-off" in response.json()["detail"]
    assert client.get(CLAIM).json()["paid_amount"] is None


def test_sign_off_releases_payment(client):
    decide(client, payout=1250.0)
    claim = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"}).json()
    assert claim["status"] == "decided"
    assert claim["signed_off_by"] == "HND-01"
    assert claim["paid_amount"] == 1250.0
    assert client.post(f"{CLAIM}/pay", json={"amount": 1250.0}).status_code == 409


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_cannot_pay_unless_approved(client, decision):
    decide(client, decision=decision, payout=0)
    assert client.post(f"{CLAIM}/pay", json={"amount": 420.0}).status_code == 409


def test_cannot_pay_wrong_amount(client):
    decide(client)
    assert client.post(f"{CLAIM}/pay", json={"amount": 500.0}).status_code == 409


def test_cannot_pay_twice(client):
    decide(client)
    client.post(f"{CLAIM}/pay", json={"amount": 420.0})
    assert client.post(f"{CLAIM}/pay", json={"amount": 420.0}).status_code == 409


def test_cannot_pay_a_waiting_claim(client):
    assert client.post(f"{CLAIM}/pay", json={"amount": 420.0}).status_code == 409


def test_unknown_decision(client):
    assert decide(client, decision="maybe").status_code == 422


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_no_payout_unless_approved(client, decision):
    assert decide(client, decision=decision, payout=10.0).status_code == 422


def test_sign_off_needs_awaiting_signoff(client):
    decide(client)
    response = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"})
    assert response.status_code == 409


def test_sign_off_unknown_handler(client):
    decide(client, payout=1250.0)
    response = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-99"})
    assert response.status_code == 404
