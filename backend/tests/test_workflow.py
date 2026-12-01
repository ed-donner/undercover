import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.main import app

TRAINEE = {"handler_id": "HND-09", "name": "Trainee", "can_approve_over_limit": False}


def decide(
    client: TestClient, claim_id: str, decision: str, payout: float
) -> dict[str, Any]:
    client.post(f"/api/claims/{claim_id}/start")
    response = client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "calculation": "The arithmetic",
            "reason": "The reason.",
            "policy_section": "Section 3, Trip Delay",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def pay(client: TestClient, claim_id: str, amount: float):
    return client.post(f"/api/claims/{claim_id}/pay", json={"amount": amount})


def test_start_claim(client: TestClient):
    response = client.post("/api/claims/CLM-1001/start")
    assert response.json()["status"] == "in_progress"
    again = client.post("/api/claims/CLM-1001/start")
    assert again.status_code == 409
    assert "not waiting" in again.json()["detail"]


def test_start_unknown_claim(client: TestClient):
    assert client.post("/api/claims/CLM-9999/start").status_code == 404


def fail(client: TestClient, claim_id: str, reason: str = "The model timed out."):
    return client.post(
        f"/api/claims/{claim_id}/fail", json={"thread_id": "t1", "reason": reason}
    )


def test_a_failed_claim_goes_back_then_to_a_handler(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    first = fail(client, "CLM-1001").json()
    assert first["status"] == "waiting"
    assert first["failures"] == 1
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps[-1]["kind"] == "error"
    assert steps[-1]["text"].startswith("The model timed out. The claim is back")

    client.post("/api/claims/CLM-1001/start")
    second = fail(client, "CLM-1001").json()
    assert second["status"] == "needs_handler"
    assert second["failures"] == 2
    assert (
        "left for a handler"
        in client.get("/api/claims/CLM-1001/steps").json()[-1]["text"]
    )
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    listed = {c["claim_id"]: c for c in client.get("/api/claims").json()}
    assert listed["CLM-1001"]["failures"] == 2


def test_fail_needs_a_claim_in_progress(client: TestClient):
    assert fail(client, "CLM-1001").status_code == 409
    decide(client, "CLM-1002", "decline", 0)
    assert fail(client, "CLM-1002").status_code == 409
    assert fail(client, "CLM-9999").status_code == 404


def test_decision_needs_a_claim_in_progress(client: TestClient):
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "calculation": "",
            "reason": "",
            "policy_section": "",
        },
    )
    assert response.status_code == 409


def test_second_decision_refused(client: TestClient):
    decide(client, "CLM-1001", "decline", 0)
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "approve",
            "payout": 420,
            "calculation": "",
            "reason": "",
            "policy_section": "",
        },
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    ("decision", "payout", "status", "message"),
    [
        ("approve", 0, 409, "above $0.00"),
        ("approve", 420.01, 409, "more than the $420.00 claimed"),
        ("decline", 10, 409, "payout of $0.00"),
        ("refer", 10, 409, "payout of $0.00"),
        ("approve", -5, 422, ""),
        ("pay", 0, 422, ""),
    ],
)
def test_payouts_that_do_not_fit_are_refused(
    client: TestClient, decision: str, payout: float, status: int, message: str
):
    client.post("/api/claims/CLM-1001/start")
    response = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": decision,
            "payout": payout,
            "calculation": "",
            "reason": "",
            "policy_section": "",
        },
    )
    assert response.status_code == status
    assert message in str(response.json()["detail"])
    assert client.get("/api/claims/CLM-1001").json()["decision"] is None


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_decline_or_refer_is_decided(client: TestClient, decision: str):
    claim = decide(client, "CLM-1001", decision, 0)
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == decision
    assert claim["decision"]["payout"] == 0


def test_approve_and_pay(client: TestClient):
    claim = decide(client, "CLM-1001", "approve", 420)
    assert claim["status"] == "decided"
    assert claim["payment"] is None
    paid = pay(client, "CLM-1001", 420.00).json()
    assert paid["payment"]["amount"] == 420.0
    listed = client.get("/api/claims").json()[0]
    assert (listed["decision"], listed["payout"], listed["paid"]) == (
        "approve",
        420.0,
        True,
    )


def test_payment_refused_for_wrong_amount_twice_or_declined(client: TestClient):
    decide(client, "CLM-1001", "approve", 420)
    wrong = pay(client, "CLM-1001", 400)
    assert wrong.status_code == 409
    assert "does not match the approved payout of $420.00" in wrong.json()["detail"]
    assert pay(client, "CLM-1001", 420).status_code == 200
    assert pay(client, "CLM-1001", 420).status_code == 409
    decide(client, "CLM-1002", "decline", 0)
    assert pay(client, "CLM-1002", 100).status_code == 409
    assert pay(client, "CLM-1004", 100).status_code == 409


def test_payment_in_floating_point_matches(client: TestClient):
    decide(client, "CLM-1003", "approve", 0.1 + 0.2)
    assert pay(client, "CLM-1003", 0.3).status_code == 200


def test_exactly_the_limit_needs_no_sign_off(client: TestClient):
    claim = decide(client, "CLM-1003", "approve", 1000.00)
    assert claim["status"] == "decided"
    assert pay(client, "CLM-1003", 1000.00).status_code == 200


def test_a_cent_over_the_limit_needs_sign_off(client: TestClient):
    claim = decide(client, "CLM-1003", "approve", 1000.01)
    assert claim["status"] == "awaiting_signoff"


def test_payment_over_the_limit_is_held_until_sign_off(client: TestClient):
    claim = decide(client, "CLM-1003", "approve", 2400)
    assert claim["status"] == "awaiting_signoff"
    held = pay(client, "CLM-1003", 2400)
    assert held.status_code == 409
    assert "needs a handler's sign-off" in held.json()["detail"]
    assert client.get("/api/claims/CLM-1003").json()["payment"] is None

    signed = client.post("/api/claims/CLM-1003/sign-off", json={"handler_id": "HND-01"})
    claim = signed.json()
    assert claim["status"] == "decided"
    assert claim["sign_off"]["handler_id"] == "HND-01"
    assert claim["payment"]["amount"] == 2400.0
    assert pay(client, "CLM-1003", 2400).status_code == 409


def test_sign_off_refusals(client: TestClient, database: Path):
    response = client.post(
        "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"}
    )
    assert response.status_code == 409
    response = client.post(
        "/api/claims/CLM-1003/sign-off", json={"handler_id": "HND-99"}
    )
    assert response.status_code == 404

    with sqlite3.connect(database) as db:
        db.execute(
            "INSERT INTO handlers VALUES ('HND-09', ?)",
            (json.dumps(TRAINEE),),
        )
    decide(client, "CLM-1003", "approve", 2400)
    response = client.post(
        "/api/claims/CLM-1003/sign-off", json={"handler_id": "HND-09"}
    )
    assert response.status_code == 403
    assert client.get("/api/claims/CLM-1003").json()["status"] == "awaiting_signoff"


def test_steps_in_order(client: TestClient):
    for n in range(3):
        client.post(
            "/api/claims/CLM-1001/steps",
            json={"thread_id": "t1", "kind": "message", "text": f"Step {n}"},
        )
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["text"] for s in steps] == ["Step 0", "Step 1", "Step 2"]
    assert {s["thread_id"] for s in steps} == {"t1"}
    assert client.get("/api/claims/CLM-1002/steps").json() == []
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_claims_in_progress_are_released_on_start_up(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    decide(client, "CLM-1002", "decline", 0)
    with TestClient(app) as restarted:
        assert restarted.get("/api/claims/CLM-1001").json()["status"] == "waiting"
        assert restarted.get("/api/claims/CLM-1002").json()["status"] == "decided"


def test_get_instructions(client: TestClient):
    folder = Path("backend/instructions")
    assert client.get("/api/instructions").json() == {
        "queue": (folder / "queue.md").read_text(encoding="utf-8"),
        "detective": (folder / "detective.md").read_text(encoding="utf-8"),
        "claim": (folder / "claim.md").read_text(encoding="utf-8"),
    }
