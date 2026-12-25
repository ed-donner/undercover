"""API contracts and payment controls, including concurrent mutations."""

import inspect
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.routing import APIRoute

from backend.main import router

CLAIM = "/api/claims/CLM-1001"


def decision(payout="1000.01", outcome="approve", thread="t"):
    return {
        "thread_id": thread,
        "outcome": outcome,
        "payout": payout,
        "calculation": f"Eligible expenses = USD {payout}.",
        "explanation": (
            "The covered delay meets the waiting period. Receipts support the expenses."
        ),
        "policy_references": [3, 10],
    }


def prepare(client, payout="1000.01", outcome="approve"):
    assert client.post(f"{CLAIM}/start", json={"thread_id": "t"}).status_code == 200
    response = client.post(f"{CLAIM}/decision", json=decision(payout, outcome))
    assert response.status_code == 200
    return response.json()


def test_read_contracts(client):
    queue = client.get("/api/claims").json()
    assert len(queue) == 25
    assert queue[0]["claim_id"] == "CLM-1001"
    assert {row["state"] for row in queue} == {"waiting"}
    detail = client.get(CLAIM).json()
    assert detail["source"]["documents"][0]["content"]
    for path in (
        "/api/policies/POL-2001",
        "/api/customers/CUS-3001",
        "/api/plans",
        "/api/handlers",
        "/api/policy-wording",
        "/api/instructions",
    ):
        assert client.get(path).status_code == 200
    assert client.get("/api/customers/CUS-3001").json()["previous_claims"]
    assert client.get("/api/policies/POL-2001").json()["trip"]
    for path in (
        "/api/claims/missing",
        "/api/policies/missing",
        "/api/customers/missing",
        "/api/claims/missing/activity",
    ):
        assert client.get(path).status_code == 404
    assert client.get("/api/files/data/evals/decisions.json").status_code == 404
    assert (
        client.post("/api/claims/missing/start", json={"thread_id": "t"}).status_code
        == 404
    )


def test_openapi_contract(client):
    schema = client.get("/openapi.json").json()
    operations = [op for path in schema["paths"].values() for op in path.values()]
    ids = [op["operationId"] for op in operations]
    assert len(ids) == len(set(ids))
    for op in operations:
        assert "\n" not in op["description"]
        assert all(param["required"] for param in op.get("parameters", []))
        if "requestBody" in op:
            assert op["requestBody"]["required"]
            ref = op["requestBody"]["content"]["application/json"]["schema"]["$ref"]
            model = schema["components"]["schemas"][ref.rsplit("/", 1)[1]]
            assert set(model["required"]) == set(model["properties"])
    for route in router.routes:
        assert isinstance(route, APIRoute)
        doc = inspect.getdoc(route.endpoint)
        assert doc is not None
        assert len(doc.splitlines()) == 1
    assert (
        "requestBody" not in schema["paths"]["/api/claims/{claim_id}/process"]["post"]
    )


@pytest.mark.parametrize("amount", ["999.99", "1000.00", "1000.01"])
def test_payment_boundaries(client, amount):
    state = prepare(client, amount)

    def payment():
        return client.post(
            f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": amount}
        )

    if amount == "1000.01":
        assert state["state"] == "waiting_for_sign_off"
        before = client.get(CLAIM).json()
        activity = client.get(f"{CLAIM}/activity").json()
        assert payment().status_code == 409
        assert client.get(CLAIM).json() == before
        assert client.get(f"{CLAIM}/activity").json() == activity
        assert (
            client.post(f"{CLAIM}/sign-off", json={"handler_id": "missing"}).status_code
            == 404
        )
        store = client.app.state.store
        with store.connect() as db:
            db.execute("""UPDATE records SET data=json_set(data,
                       '$.can_approve_over_limit', json('false'))
                       WHERE kind='handlers' AND id='HND-03'""")
        assert (
            client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-03"}).status_code
            == 409
        )
        result = client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"}).json()
        assert result["state"] == "decided"
        assert result["sign_off"]["amount"] == amount
        assert result["sign_off"]["handler_id"] == "HND-01"
        assert result["sign_off"]["timestamp"]
        assert result["sign_off"]["decision_id"] > 0
        assert result["payment"] is None
        assert (
            client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"}).status_code
            == 409
        )
    else:
        assert state["state"] == "decided"
    assert payment().status_code == 200
    assert payment().status_code == 409
    assert client.get(CLAIM).json()["payment"]["amount"] == amount
    kinds = [event["kind"] for event in client.get(f"{CLAIM}/activity").json()]
    assert kinds[0:2] == ["run_started", "decision"]
    assert kinds[-1] == "payment"


@pytest.mark.parametrize("outcome", ["decline", "refer"])
def test_nonpayable_decisions(client, outcome):
    assert (
        client.post(
            f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": "1"}
        ).status_code
        == 409
    )
    result = prepare(client, "0", outcome)
    assert result["state"] == "decided"
    assert result["decision"]["outcome"] == outcome
    assert (
        client.post(
            f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": "0"}
        ).status_code
        == 409
    )
    assert (
        client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"}).status_code
        == 409
    )


def test_invalid_mutations_leave_state_unchanged(client):
    assert client.post(f"{CLAIM}/decision", json=decision()).status_code == 409
    assert client.post(f"{CLAIM}/start", json={}).status_code == 422
    client.post(f"{CLAIM}/start", json={"thread_id": "t"})
    assert client.post(f"{CLAIM}/start", json={"thread_id": "other"}).status_code == 409
    assert (
        client.post(f"{CLAIM}/decision", json=decision(thread="other")).status_code
        == 409
    )
    assert (
        client.post(f"{CLAIM}/decision", json=decision("1", "decline")).status_code
        == 409
    )
    assert client.post(f"{CLAIM}/decision", json=decision("-1")).status_code == 422
    assert (
        client.post(
            f"{CLAIM}/decision", json={**decision(), "policy_references": [13]}
        ).status_code
        == 422
    )
    assert client.post(f"{CLAIM}/decision", json=decision("1000.00")).status_code == 200
    assert client.post(f"{CLAIM}/decision", json=decision()).status_code == 409
    assert (
        client.post(
            f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": "999.99"}
        ).status_code
        == 409
    )
    assert client.get(CLAIM).json()["payment"] is None


def test_ordered_activity_and_thread_ownership(client):
    client.post(f"{CLAIM}/start", json={"thread_id": "t"})
    event = {"thread_id": "t", "kind": "tool_action", "summary": "Read evidence"}
    assert client.post(f"{CLAIM}/activity", json=event).status_code == 200
    assert (
        client.post(
            f"{CLAIM}/activity", json={**event, "thread_id": "other"}
        ).status_code
        == 409
    )
    assert (
        client.post(f"{CLAIM}/activity", json={**event, "kind": "decision"}).status_code
        == 422
    )
    events = client.get(f"{CLAIM}/activity").json()
    assert len(events) == 2
    assert events[0]["id"] < events[1]["id"]
    assert events[0]["timestamp"] <= events[1]["timestamp"]
    assert events[1]["claim_id"] == "CLM-1001"
    assert events[1]["thread_id"] == "t"


def test_competing_payments_are_serialized(client):
    prepare(client, "1000.00")

    def pay(_):
        return client.post(
            f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": "1000"}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(pay, range(2)))
    assert sorted(results) == [200, 409]
    events = client.get(f"{CLAIM}/activity").json()
    assert len([e for e in events if e["kind"] == "payment"]) == 1
