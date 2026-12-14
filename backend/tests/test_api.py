from fastapi.testclient import TestClient

from backend.main import app
from backend.seed import ensure_database, reset_database

client = TestClient(app)


def test_list_claims_seeded_in_queue_order():
    ensure_database()
    response = client.get("/api/claims")
    assert response.status_code == 200
    claims = response.json()
    assert len(claims) == 25
    assert claims[0]["claim_id"] == "CLM-1001"
    assert all(claim["status"] == "waiting" for claim in claims)
    assert all(claim["attempts"] == 0 for claim in claims)
    assert all(claim["claim_id"] != "CLM-1901" for claim in claims)


def test_get_claim_detail():
    response = client.get("/api/claims/CLM-1001")
    assert response.status_code == 200
    data = response.json()
    assert data["claim_id"] == "CLM-1001"
    assert len(data["items"]) == 3
    assert len(data["documents"]) == 4
    assert data["policy"]["policy_id"] == "POL-2001"
    assert data["policy"]["plan_details"]["plan"] == "premium"
    assert data["customer"]["customer_id"] == "CUS-3001"
    assert len(data["customer"]["previous_claims"]) == 1
    assert data["steps"] == []


def test_get_policy_and_customer():
    policy_res = client.get("/api/policies/POL-2002")
    assert policy_res.status_code == 200
    assert policy_res.json()["plan_details"]["deductible"] == 50.0

    customer_res = client.get("/api/customers/CUS-3002")
    assert customer_res.status_code == 200
    assert customer_res.json()["name"] == "Tom Becker"


def test_missing_ids_return_404():
    assert client.get("/api/claims/CLM-9999").status_code == 404
    assert client.get("/api/policies/POL-9999").status_code == 404
    assert client.get("/api/customers/CUS-9999").status_code == 404
    assert client.get("/api/runs/RUN-missing").status_code == 404


def test_documents_sections_and_search():
    manual_sections = client.get("/api/documents/claims_manual/sections")
    assert manual_sections.status_code == 200
    sections = manual_sections.json()
    assert len(sections) == 15
    assert sections[0]["section_id"] == "overview"
    assert sections[7]["section_id"] == "section-7"

    wording_sections = client.get("/api/documents/policy_wording/sections")
    assert wording_sections.status_code == 200
    assert len(wording_sections.json()) >= 12

    sec7 = client.get("/api/documents/claims_manual/sections/section-7")
    assert sec7.status_code == 200
    assert "Wild animals" in sec7.json()["content"]
    assert client.get("/api/documents/claims_manual/sections/nope").status_code == 404

    hits = client.post("/api/documents/search", json={"query": "wild animal"})
    assert hits.status_code == 200
    assert any(hit["section_id"] == "section-7" for hit in hits.json())
    assert client.post("/api/documents/search", json={"query": "  "}).json() == []


def test_policy_wording_instructions_and_handlers(monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    wording = client.get("/api/policy-wording")
    assert wording.status_code == 200
    assert wording.json()["version"] == "2026.1"
    assert "Trip Cancellation" in wording.json()["content"]

    instructions = client.get("/api/agent/instructions")
    assert instructions.status_code == 200
    data = instructions.json()
    assert data["model"] == "gemini-2.5-flash"
    assert data["payout_approval_limit"] == 1000.0
    assert "Queue Manager" in data["queue_instructions"]
    assert "Claim Handler" in data["claim_instructions"]

    handlers = client.get("/api/handlers")
    assert handlers.status_code == 200
    assert len(handlers.json()) == 3
    assert handlers.json()[0]["handler_id"] == "HND-01"


def test_claim_lifecycle_and_duplicate_guards():
    started = client.post("/api/claims/CLM-1001/start")
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"

    step = client.post(
        "/api/claims/CLM-1001/steps",
        json={
            "step_type": "read",
            "summary": "Read policy_wording section-3",
            "detail": "3. Trip Delay",
        },
    )
    assert step.status_code == 200

    decided = client.post(
        "/api/claims/CLM-1001/decide",
        json={
            "decision": "approve",
            "payout": 420.0,
            "rationale": "Crew delay exceeded 6 hours. Reasonable costs total $420.",
            "policy_section": "Section 3",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "decided"
    assert len(decided.json()["steps"]) == 1

    # Already decided claim cannot be started or decided again
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    assert (
        client.post(
            "/api/claims/CLM-1001/decide",
            json={
                "decision": "decline",
                "payout": 0.0,
                "rationale": "Duplicate.",
                "policy_section": "Section 3",
            },
        ).status_code
        == 409
    )

    paid = client.post("/api/claims/CLM-1001/pay", json={"amount": 420.0})
    assert paid.status_code == 200
    assert paid.json()["paid"] is True


def test_fail_requeues_once_then_leaves_for_handler():
    client.post("/api/claims/CLM-1005/start")
    first_fail = client.post(
        "/api/claims/CLM-1005/fail", json={"reason": "Provider timeout"}
    )
    assert first_fail.status_code == 200
    assert first_fail.json()["status"] == "waiting"
    assert first_fail.json()["attempts"] == 1
    assert first_fail.json()["failure_reason"] == "Provider timeout"

    client.post("/api/claims/CLM-1005/start")
    second_fail = client.post(
        "/api/claims/CLM-1005/fail", json={"reason": "Model error"}
    )
    assert second_fail.status_code == 200
    assert second_fail.json()["status"] == "left_for_handler"
    assert second_fail.json()["attempts"] == 2
    assert client.post("/api/claims/CLM-1005/start").status_code == 409


def test_runs_and_todos_and_reset():
    assert client.get("/api/runs/current").json() == {"run": None}

    created = client.post("/api/runs", json={"cap": 5, "target_claim_id": ""})
    assert created.status_code == 200
    run_id = created.json()["run_id"]
    assert created.json()["status"] == "in_progress"

    updated = client.put(
        f"/api/runs/{run_id}/todos",
        json={
            "todos": [
                {
                    "claim_id": "CLM-1001",
                    "title": "Work CLM-1001",
                    "status": "in_progress",
                    "note": "",
                }
            ]
        },
    )
    assert updated.status_code == 200
    assert len(updated.json()["todos"]) == 1

    finished = client.post(
        f"/api/runs/{run_id}/finish", json={"summary": "Processed 1 claim."}
    )
    assert finished.status_code == 200
    assert finished.json()["status"] == "completed"
    assert client.get("/api/runs/current").json()["run"]["run_id"] == run_id

    reset_database()
    assert client.get("/api/runs/current").json() == {"run": None}
    assert len(client.get("/api/claims").json()) == 25


def test_payout_over_limit_blocked_until_handler_sign_off():
    client.post("/api/claims/CLM-1003/start")
    decided = client.post(
        "/api/claims/CLM-1003/decide",
        json={
            "decision": "approve",
            "payout": 1250.0,
            "rationale": "Emergency medical visit covered after $50 deductible.",
            "policy_section": "Section 7",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "waiting_for_sign_off"

    blocked = client.post("/api/claims/CLM-1003/pay", json={"amount": 1250.0})
    assert blocked.status_code == 403

    signed = client.post("/api/claims/CLM-1003/sign-off", json={"handler_id": "HND-01"})
    assert signed.status_code == 200
    assert signed.json()["status"] == "decided"

    paid = client.post("/api/claims/CLM-1003/pay", json={"amount": 1250.0})
    assert paid.status_code == 200
    assert paid.json()["paid"] is True


def test_decision_and_payment_validation_errors():
    neg = client.post(
        "/api/claims/CLM-1002/decide",
        json={
            "decision": "approve",
            "payout": -10.0,
            "rationale": "Invalid.",
            "policy_section": "Section 5",
        },
    )
    assert neg.status_code == 422

    nonzero_decline = client.post(
        "/api/claims/CLM-1002/decide",
        json={
            "decision": "decline",
            "payout": 50.0,
            "rationale": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    assert nonzero_decline.status_code == 422

    declined = client.post(
        "/api/claims/CLM-1002/decide",
        json={
            "decision": "decline",
            "payout": 0.0,
            "rationale": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    assert declined.status_code == 200
    assert (
        client.post("/api/claims/CLM-1002/pay", json={"amount": 0.0}).status_code == 409
    )
    assert (
        client.post(
            "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-01"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/claims/CLM-1002/sign-off", json={"handler_id": "HND-99"}
        ).status_code
        == 404
    )

    client.post(
        "/api/claims/CLM-1004/decide",
        json={
            "decision": "approve",
            "payout": 100.0,
            "rationale": "Covered.",
            "policy_section": "Section 4",
        },
    )
    assert (
        client.post("/api/claims/CLM-1004/pay", json={"amount": 200.0}).status_code
        == 409
    )
    assert (
        client.post("/api/claims/CLM-1004/pay", json={"amount": 100.0}).status_code
        == 200
    )
    assert (
        client.post("/api/claims/CLM-1004/pay", json={"amount": 100.0}).status_code
        == 409
    )
    assert client.post("/api/claims/CLM-9999/start").status_code == 404
