from fastapi.testclient import TestClient

from backend import reseed
from backend.main import app

client = TestClient(app)


def release(claim_id, reason="timeout"):
    return client.post(f"/api/claims/{claim_id}/release", json={"reason": reason})


def claim(claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def test_a_failed_claim_goes_back_then_to_a_handler():
    client.post("/api/claims/CLM-1001/start")
    assert release("CLM-1001").json() == {"state": "waiting"}
    assert claim("CLM-1001")["attempts"] == 1
    client.post("/api/claims/CLM-1001/start")
    assert release("CLM-1001", "model error").json() == {"state": "needs_handler"}
    result = claim("CLM-1001")
    assert (result["state"], result["attempts"]) == ("needs_handler", 2)
    assert [s["text"] for s in result["steps"]] == [
        "Attempt 1 failed: timeout",
        "Attempt 2 failed: model error",
    ]
    assert client.post("/api/claims/CLM-1001/start").status_code == 409


def test_only_a_claim_in_progress_is_released():
    assert release("CLM-1001").status_code == 409
    client.post("/api/claims/CLM-1002/start")
    client.post(
        "/api/claims/CLM-1002/decision",
        json={
            "decision": "approve",
            "payout": 100,
            "explanation": "Covered.",
            "policy_section": "Section 3",
        },
    )
    assert release("CLM-1002").status_code == 409
    assert claim("CLM-1002")["state"] == "decided"
    assert release("CLM-0").status_code == 404


def test_a_released_claim_is_decided_and_paid_once():
    client.post("/api/claims/CLM-1001/start")
    release("CLM-1001")
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    decision = {
        "decision": "approve",
        "payout": 100,
        "explanation": "Covered.",
        "policy_section": "Section 3",
    }
    assert (
        client.post("/api/claims/CLM-1001/decision", json=decision).status_code == 200
    )
    assert (
        client.post("/api/claims/CLM-1001/decision", json=decision).status_code == 409
    )
    pay = {"amount": 100}
    assert client.post("/api/claims/CLM-1001/payment", json=pay).status_code == 200
    assert client.post("/api/claims/CLM-1001/payment", json=pay).status_code == 409


def test_a_run_releases_claims_left_in_progress():
    client.post("/api/claims/CLM-1001/start")
    run = client.post("/api/runs", json={"cap": 5}).json()
    assert (run["cap"], run["todos"], run["summary"]) == (5, [], None)
    result = claim("CLM-1001")
    assert (result["state"], result["attempts"]) == ("waiting", 1)


def test_runs_and_todos():
    assert client.get("/api/runs/latest").status_code == 404
    client.post("/api/runs", json={"cap": 2})
    run_id = client.post("/api/runs", json={"cap": 3}).json()["run_id"]
    todos = [
        {"content": "CLM-1001", "status": "done"},
        {"content": "CLM-1002", "status": "to_do"},
    ]
    client.post(f"/api/runs/{run_id}/todos", json={"todos": todos})
    client.post(f"/api/runs/{run_id}/todos", json={"todos": todos[:1]})
    client.post(f"/api/runs/{run_id}/finish", json={"summary": "One claim."})
    latest = client.get("/api/runs/latest").json()
    assert (latest["run_id"], latest["cap"]) == (run_id, 3)
    assert latest["todos"] == todos[:1]
    assert latest["summary"] == "One claim."
    bad = [{"content": "CLM-1001", "status": "skipped"}]
    assert (
        client.post(f"/api/runs/{run_id}/todos", json={"todos": bad}).status_code == 422
    )
    assert client.post("/api/runs/99/todos", json={"todos": []}).status_code == 404
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422


def test_sections():
    manual = client.get("/api/documents/claims-manual/sections").json()
    wording = client.get("/api/documents/policy-wording/sections").json()
    assert (len(manual), len(wording)) == (14, 12)
    assert manual[8] == {"number": "9", "title": "Repeat claims"}
    section = client.get("/api/documents/claims-manual/sections/9").json()
    assert section["document"] == "Claims manual"
    assert section["title"] == "Repeat claims"
    assert "third claim within any 12 month period" in section["text"]
    assert client.get("/api/documents/evals/sections").status_code == 404
    assert client.get("/api/documents/claims-manual/sections/99").status_code == 404


def test_instructions():
    instructions = client.get("/api/instructions").json()
    assert "Running the queue" in instructions["queue"]
    assert "UnderCover Agent" in instructions["claim"]


def test_reseed(capsys):
    client.post("/api/claims/CLM-1001/start")
    reseed.main()
    assert "Reseeded" in capsys.readouterr().out
    assert claim("CLM-1001")["state"] == "waiting"
