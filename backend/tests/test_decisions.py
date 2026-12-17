import json
from contextlib import closing

from backend.db import connect

CLAIM = "/api/claims/CLM-1001"


def start(client, path=CLAIM):
    response = client.post(f"{path}/start", json={"thread_id": "thread-1"})
    assert response.status_code == 200
    return response.json()


def decide(client, decision, payout, path=CLAIM):
    return client.post(
        f"{path}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "The reason in two or three sentences.",
            "policy_section": "3. Trip Delay",
        },
    )


def pay(client, amount, path=CLAIM):
    return client.post(f"{path}/payment", json={"amount": amount})


def sign_off(client, handler_id, path=CLAIM):
    return client.post(f"{path}/sign-off", json={"handler_id": handler_id})


def test_start(client):
    claim = start(client)
    assert claim["status"] == "in_progress"
    steps = client.get(f"{CLAIM}/steps").json()
    assert [(s["kind"], s["thread_id"]) for s in steps] == [("start", "thread-1")]


def test_start_restarts_a_stalled_claim(client):
    start(client)
    decide(client, "approve", 420.0)
    claim = start(client)
    assert claim["status"] == "in_progress"
    assert claim["decision"] is None


def test_cannot_start_a_decided_claim(client):
    start(client)
    decide(client, "decline", 0)
    response = client.post(f"{CLAIM}/start", json={"thread_id": "thread-2"})
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is decided, so it can't be started"


def test_steps(client):
    start(client)
    for kind, name in [("tool_call", "get_claim"), ("tool_result", "get_claim")]:
        response = client.post(
            f"{CLAIM}/steps",
            json={"thread_id": "thread-1", "kind": kind, "name": name, "content": "{}"},
        )
        assert response.status_code == 200
    steps = client.get(f"{CLAIM}/steps").json()
    assert [s["kind"] for s in steps] == ["start", "tool_call", "tool_result"]
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert client.get("/api/claims/CLM-1002/steps").json() == []


def test_steps_on_unknown_claim(client):
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_decline(client):
    start(client)
    response = decide(client, "decline", 0)
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "decline"
    assert claim["decision"]["reason"] == "The reason in two or three sentences."
    assert claim["decision"]["policy_section"] == "3. Trip Delay"


def test_decline_cannot_pay(client):
    start(client)
    assert decide(client, "decline", 50).status_code == 422


def test_cannot_decide_a_waiting_claim(client):
    response = decide(client, "decline", 0)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 is waiting, so it can't be decided"


def test_refer(client):
    start(client)
    claim = decide(client, "refer", 0).json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "refer"
    assert claim["decision"]["payout"] == 0


def test_approve_and_pay(client):
    start(client)
    assert decide(client, "approve", 420.0).json()["status"] == "in_progress"
    response = pay(client, 420.0)
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    assert claim["sign_off"] is None
    second = pay(client, 420.0)
    assert second.status_code == 409
    assert second.json()["detail"] == "CLM-1001 is already paid"


def test_payment_must_match_the_payout(client):
    start(client)
    decide(client, "approve", 420.0)
    response = pay(client, 500.0)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "$500.00 doesn't match the approved payout of $420.00"
    )


def test_cannot_pay_a_declined_claim(client):
    start(client)
    decide(client, "decline", 0)
    response = pay(client, 100.0)
    assert response.status_code == 409
    assert response.json()["detail"] == "CLM-1001 has no approval to pay"


def test_payout_over_the_limit_waits_for_sign_off(client):
    start(client)
    claim = decide(client, "approve", 1250.0).json()
    assert claim["status"] == "awaiting_sign_off"
    response = pay(client, 1250.0)
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "A payout over $1,000.00 needs a handler's sign-off. "
        "The payment waits until a handler signs off."
    )
    claim = client.get(CLAIM).json()
    assert claim["payment"] is None
    assert claim["status"] == "awaiting_sign_off"


def test_payout_at_the_limit_needs_no_sign_off(client):
    start(client)
    assert decide(client, "approve", 1000.0).json()["status"] == "in_progress"
    assert pay(client, 1000.0).status_code == 200


def test_sign_off_pays(client):
    start(client)
    decide(client, "approve", 1250.0)
    response = sign_off(client, "HND-01")
    assert response.status_code == 200
    claim = response.json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 1250.0
    assert claim["sign_off"]["handler_name"] == "Dana Whitfield"
    assert client.get(CLAIM).json()["sign_off"]["handler_id"] == "HND-01"
    assert pay(client, 1250.0).status_code == 409


def test_sign_off_needs_a_claim_waiting_for_it(client):
    start(client)
    decide(client, "approve", 420.0)
    response = sign_off(client, "HND-01")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "CLM-1001 is in progress, so it has no payout waiting for sign-off"
    )


def test_sign_off_by_unknown_handler(client):
    start(client)
    decide(client, "approve", 1250.0)
    assert sign_off(client, "HND-99").status_code == 404


def test_sign_off_needs_a_handler_who_can_approve(client):
    with closing(connect()) as conn, conn:
        handler = json.loads(
            conn.execute(
                "SELECT data FROM handlers WHERE handler_id = 'HND-03'"
            ).fetchone()["data"]
        )
        handler["can_approve_over_limit"] = False
        conn.execute(
            "UPDATE handlers SET data = ? WHERE handler_id = 'HND-03'",
            (json.dumps(handler),),
        )
    start(client)
    decide(client, "approve", 1250.0)
    response = sign_off(client, "HND-03")
    assert response.status_code == 403
    assert client.get(CLAIM).json()["payment"] is None


def test_queue_shows_decisions(client):
    start(client)
    decide(client, "approve", 1250.0)
    first = client.get("/api/claims").json()[0]
    assert first["status"] == "awaiting_sign_off"
    assert first["decision"] == "approve"
    assert first["payout"] == 1250.0
