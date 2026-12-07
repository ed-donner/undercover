import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)


def decide(claim_id, decision="approve", payout=420.0):
    client.post(f"/api/claims/{claim_id}/start")
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "explanation": "Covered.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def state(claim_id):
    return client.get(f"/api/claims/{claim_id}").json()["state"]


def payments():
    return db.connect().execute("SELECT COUNT(*) FROM payments").fetchone()[0]


def test_small_approval_is_decided():
    assert decide("CLM-1001").json() == {"state": "decided"}
    assert client.post("/api/claims/CLM-1001/payment", json={"amount": 420}).json() == {
        "paid": 420
    }
    assert state("CLM-1001") == "decided"


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_and_refer_are_decided(decision):
    assert decide("CLM-1001", decision, 0).json() == {"state": "decided"}
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decision"]["decision"] == decision
    response = client.post("/api/claims/CLM-1001/payment", json={"amount": 0})
    assert response.status_code == 409


def test_large_approval_waits_for_sign_off():
    claim_id = next(
        c["claim_id"]
        for c in client.get("/api/claims").json()
        if c["amount_claimed"] > 1250
    )
    assert decide(claim_id, payout=1250.0).json() == {"state": "awaiting_sign_off"}
    pay = {"amount": 1250.0}
    assert client.post(f"/api/claims/{claim_id}/payment", json=pay).status_code == 409
    assert payments() == 0
    sign_off = client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": "HND-01"}
    )
    assert sign_off.status_code == 200
    assert (
        client.post(
            f"/api/claims/{claim_id}/payment", json={"amount": 1249}
        ).status_code
        == 409
    )
    assert client.post(f"/api/claims/{claim_id}/payment", json=pay).status_code == 200
    assert client.post(f"/api/claims/{claim_id}/payment", json=pay).status_code == 409
    assert payments() == 1
    claim = client.get(f"/api/claims/{claim_id}").json()
    assert (claim["state"], claim["paid"], claim["signed_off_by"]) == (
        "decided",
        1250.0,
        "HND-01",
    )


def test_limit_itself_is_paid_without_sign_off():
    claim_id = next(
        c["claim_id"]
        for c in client.get("/api/claims").json()
        if c["amount_claimed"] >= 1000
    )
    assert decide(claim_id, payout=1000.0).json() == {"state": "decided"}
    assert (
        client.post(
            f"/api/claims/{claim_id}/payment", json={"amount": 1000}
        ).status_code
        == 200
    )


def test_sign_off_errors():
    big = [
        c["claim_id"]
        for c in client.get("/api/claims").json()
        if c["amount_claimed"] > 1000
    ]
    body = {"handler_id": "HND-01"}
    assert client.post("/api/claims/CLM-1001/sign-off", json=body).status_code == 409
    decide(big[0], payout=1001.0)
    assert (
        client.post(
            f"/api/claims/{big[0]}/sign-off", json={"handler_id": "HND-99"}
        ).status_code
        == 404
    )
    client.post(f"/api/claims/{big[0]}/sign-off", json=body)
    assert client.post(f"/api/claims/{big[0]}/sign-off", json=body).status_code == 409


def test_sign_off_needs_a_permitted_handler():
    big = next(
        c["claim_id"]
        for c in client.get("/api/claims").json()
        if c["amount_claimed"] > 1000
    )
    decide(big, payout=1001.0)
    conn = db.connect()
    conn.execute(
        "UPDATE records SET data = replace(data, 'true', 'false') WHERE key = 'HND-02'"
    )
    conn.commit()
    response = client.post(f"/api/claims/{big}/sign-off", json={"handler_id": "HND-02"})
    assert response.status_code == 409


def test_state_rules():
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    assert decide("CLM-1002", "approve", 0).status_code == 409
    assert decide("CLM-1003", "decline", 10).status_code == 409
    assert decide("CLM-1004", "approve", 1e9).status_code == 409
    assert decide("CLM-1005", "approve", -1).status_code == 422
    decision = {
        "decision": "refer",
        "payout": 0,
        "explanation": "x",
        "policy_section": "y",
    }
    assert (
        client.post("/api/claims/CLM-1006/decision", json=decision).status_code == 409
    )
    assert client.post("/api/claims/CLM-0/start").status_code == 404


def test_steps_come_back_in_order():
    for text in ["first", "second", "third"]:
        client.post("/api/claims/CLM-1001/steps", json={"kind": "tool", "text": text})
    steps = client.get("/api/claims/CLM-1001").json()["steps"]
    assert [s["text"] for s in steps] == ["first", "second", "third"]
    assert (
        client.post(
            "/api/claims/CLM-0/steps", json={"kind": "tool", "text": "x"}
        ).status_code
        == 404
    )
