import json

from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)


def start(claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(decision, payout, claim_id="CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reasons": "The reasons.",
            "policy_section": "3. Trip Delay",
        },
    )


def pay(amount, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(handler_id="HND-01", claim_id="CLM-1001"):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def test_start_claim():
    assert start().json()["state"] == "in_progress"
    assert start().json()["state"] == "in_progress"
    assert start("CLM-9999").status_code == 404


def test_cannot_start_a_decided_claim():
    start()
    decide("decline", 0)
    assert start().status_code == 409


def test_steps_come_back_in_order():
    for kind, text in [("tool_call", "get_claim {}"), ("message", "Done.")]:
        response = client.post(
            "/api/claims/CLM-1001/steps",
            json={"thread_id": "thread-1", "kind": kind, "text": text},
        )
        assert response.status_code == 200
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["thread_id"], s["kind"], s["text"]) for s in steps] == [
        ("thread-1", "tool_call", "get_claim {}"),
        ("thread-1", "message", "Done."),
    ]
    assert steps[0]["created_at"]
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_decline_and_refer_are_decided_with_no_payout():
    start()
    claim = decide("decline", 0).json()
    assert claim["state"] == "decided"
    assert claim["decision"]["decision"] == "decline"
    assert claim["decision"]["policy_section"] == "3. Trip Delay"
    start("CLM-1002")
    assert decide("refer", 0, "CLM-1002").json()["state"] == "decided"


def test_payouts_must_fit_the_decision():
    start()
    assert decide("decline", 50).status_code == 422
    assert decide("approve", 0).status_code == 422
    assert decide("approve", -5).status_code == 422


def test_a_decision_needs_a_claim_in_progress():
    assert decide("approve", 420).status_code == 409


def test_approve_and_pay():
    start()
    claim = decide("approve", 420).json()
    assert claim["state"] == "in_progress"
    claim = pay(420).json()
    assert claim["state"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    assert client.get("/api/claims").json()[0]["payout"] == 420.0


def test_payment_must_match_the_approval_and_happen_once():
    start()
    assert pay(420).status_code == 409
    decide("approve", 420)
    assert pay(400).status_code == 409
    assert pay(420).status_code == 200
    assert pay(420).status_code == 409


def test_a_payout_over_the_limit_waits_for_sign_off():
    start()
    assert decide("approve", 1250).json()["state"] == "waiting_for_sign_off"
    response = pay(1250)
    assert response.status_code == 403
    assert "sign-off" in response.json()["detail"]
    assert client.get("/api/claims/CLM-1001").json()["payment"] is None
    assert decide("approve", 900).status_code == 409


def test_sign_off_releases_the_payment():
    start()
    decide("approve", 1250)
    claim = sign_off().json()
    assert claim["state"] == "decided"
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert claim["payment"]["amount"] == 1250.0
    assert pay(1250).status_code == 409


def test_a_payout_of_exactly_the_limit_needs_no_sign_off():
    start()
    assert decide("approve", 1000).json()["state"] == "in_progress"
    assert pay(1000).json()["state"] == "decided"


def test_sign_off_needs_a_claim_waiting_and_a_known_handler():
    assert sign_off().status_code == 409
    start()
    decide("approve", 1250)
    assert sign_off("HND-99").status_code == 404


def test_sign_off_needs_a_handler_who_can_approve_over_the_limit():
    start()
    decide("approve", 1250)
    with db.transaction() as conn:
        record = json.loads(
            conn.execute(
                "SELECT record FROM handlers WHERE handler_id = 'HND-03'"
            ).fetchone()["record"]
        )
        record["can_approve_over_limit"] = False
        conn.execute(
            "UPDATE handlers SET record = ? WHERE handler_id = 'HND-03'",
            (json.dumps(record),),
        )
    assert sign_off("HND-03").status_code == 403
