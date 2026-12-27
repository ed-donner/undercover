import pytest

from backend import db
from backend.main import INSTRUCTIONS

SECTION = "Section 3, Trip Delay"


def start(client, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(client, decision="approve", payout=420.0, claim_id="CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "The delay is covered.",
            "policy_section": SECTION,
        },
    )


def pay(client, amount, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client, handler_id="HND-01", claim_id="CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def approve_over_limit(client):
    start(client)
    assert decide(client, payout=1150.0).json()["status"] == "waiting_for_sign_off"


def test_start_claim(client):
    assert start(client).json()["status"] == "in_progress"
    response = start(client)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is in progress, not waiting"


def test_steps_come_back_in_order(client):
    first = client.post(
        "/api/claims/CLM-1001/steps",
        json={"kind": "tool_call", "text": "get_claim(claim_id='CLM-1001')"},
    ).json()
    client.post(
        "/api/claims/CLM-1001/steps", json={"kind": "message", "text": "Approved."}
    )
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps[0] == first
    assert [(step["kind"], step["text"]) for step in steps] == [
        ("tool_call", "get_claim(claim_id='CLM-1001')"),
        ("message", "Approved."),
    ]
    assert client.get("/api/claims/CLM-1002/steps").json() == []


def test_steps_need_a_known_claim_and_kind(client):
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404
    step = {"kind": "message", "text": "Hello"}
    assert client.post("/api/claims/CLM-9999/steps", json=step).status_code == 404
    step = {"kind": "thought", "text": "Hello"}
    assert client.post("/api/claims/CLM-1001/steps", json=step).status_code == 422


def test_decide_needs_a_claim_in_progress(client):
    response = decide(client)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is waiting, not in progress"


@pytest.mark.parametrize(
    ("decision", "payout"),
    [("approve", 0), ("approve", -5), ("decline", 10), ("refer", 5), ("pay", 10)],
)
def test_decision_and_payout_must_fit(client, decision, payout):
    start(client)
    assert decide(client, decision, payout).status_code == 422


@pytest.mark.parametrize(
    ("decision", "payout", "status"),
    [
        ("approve", 420.0, "decided"),
        ("approve", 1000.0, "decided"),
        ("approve", 1000.01, "waiting_for_sign_off"),
        ("decline", 0, "decided"),
        ("refer", 0, "decided"),
    ],
)
def test_decision_sets_the_status(client, decision, payout, status):
    start(client)
    claim = decide(client, decision, payout).json()
    assert claim["status"] == status
    assert claim["decision"]["decision"] == decision
    assert claim["decision"]["payout"] == payout
    assert claim["decision"]["reason"] == "The delay is covered."
    assert claim["decision"]["policy_section"] == SECTION
    assert claim["payment"] is None
    queued = client.get("/api/claims").json()[0]
    assert (queued["status"], queued["decision"], queued["payout"]) == (
        status,
        decision,
        payout,
    )


def test_deciding_twice_is_refused(client):
    start(client)
    decide(client)
    assert decide(client, "decline", 0).status_code == 409


def test_pay_an_approval_within_the_limit(client):
    start(client)
    decide(client, payout=1000.0)
    claim = pay(client, 1000.0).json()
    assert claim["payment"]["amount"] == 1000.0
    assert claim["payment"]["paid_at"]
    assert claim["status"] == "decided"


def test_payment_must_match_an_unpaid_approval(client):
    assert pay(client, 420.0).json()["detail"] == "CLM-1001 has no approval to pay"
    start(client)
    assert pay(client, 420.0).status_code == 409
    decide(client)
    response = pay(client, 400.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "The approved payout for CLM-1001 is $420.00"
    assert pay(client, 420.0).status_code == 200
    response = pay(client, 420.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is already paid"


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_only_approvals_are_paid(client, decision):
    start(client)
    decide(client, decision, 0)
    assert pay(client, 0).status_code == 409


def test_payment_over_the_limit_needs_a_sign_off(client):
    approve_over_limit(client)
    response = pay(client, 1150.0)
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "A payout over $1,000.00 needs a handler's sign-off."
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["payment"] is None


def test_sign_off_pays_the_approval(client):
    approve_over_limit(client)
    claim = sign_off(client).json()
    assert claim["status"] == "decided"
    assert claim["sign_off"]["handler_id"] == "HND-01"
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert claim["sign_off"]["signed_off_at"]
    assert claim["payment"]["amount"] == 1150.0
    assert pay(client, 1150.0).json()["detail"] == "CLM-1001 is already paid"


def test_sign_off_needs_a_known_handler(client):
    approve_over_limit(client)
    response = sign_off(client, "HND-99")
    assert response.status_code == 404
    assert response.json()["detail"] == "HND-99 not found"


def test_sign_off_needs_a_claim_waiting_for_it(client):
    start(client)
    decide(client)
    response = sign_off(client)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is decided, not waiting for sign off"


def test_sign_off_needs_a_handler_who_may_give_it(client):
    with db.connect() as connection:
        connection.execute(
            "UPDATE handlers SET record = json_set(record,"
            " '$.can_approve_over_limit', json('false')) WHERE handler_id = 'HND-03'"
        )
    approve_over_limit(client)
    response = sign_off(client, "HND-03")
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Priya Raman can't sign off payouts over $1,000.00"
    )
    assert client.get("/api/claims/CLM-1001").json()["sign_off"] is None


def test_instructions(client):
    instructions = client.get("/api/instructions").json()
    assert instructions == {
        "queue": (INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        "claim": (INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    }
    assert instructions["queue"].startswith("# Running the queue")
    assert instructions["claim"].startswith("# Working a claim")


def release(client, reason="APITimeoutError: Request timed out.", claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/release", json={"reason": reason})


def test_release_puts_a_failed_claim_back_in_the_queue(client):
    start(client)
    claim = release(client).json()
    assert (claim["status"], claim["failures"]) == ("waiting", 1)
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(step["kind"], step["text"]) for step in steps] == [
        (
            "error",
            "Attempt 1 failed: APITimeoutError: Request timed out. Back in the queue.",
        )
    ]
    queued = client.get("/api/claims").json()[0]
    assert (queued["status"], queued["failures"]) == ("waiting", 1)
    assert queued["submitted_on"] == "2026-06-24"


def test_a_second_failure_leaves_the_claim_for_a_handler(client):
    start(client)
    release(client)
    start(client)
    claim = release(client, "The agent finished without recording a decision.").json()
    assert (claim["status"], claim["failures"]) == ("left_for_handler", 2)
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps[-1]["text"] == (
        "Attempt 2 failed: The agent finished without recording a decision."
        " Left for a handler."
    )
    response = start(client)
    assert response.status_code == 409
    assert response.json()["detail"] == ("CLM-1001 is left for handler, not waiting")


@pytest.mark.parametrize("decision", ["approve", "decline"])
def test_a_decided_claim_is_never_released(client, decision):
    start(client)
    decide(client, decision, 1150.0 if decision == "approve" else 0)
    response = release(client)
    assert response.status_code == 409
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["failures"] == 0
    assert claim["decision"]["decision"] == decision


def test_release_needs_a_known_claim_in_progress(client):
    assert release(client).status_code == 409
    assert release(client, claim_id="CLM-9999").status_code == 404
    assert client.get("/api/claims/CLM-1001/steps").json() == []
