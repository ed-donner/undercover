import pytest

TODOS = [
    {"claim_id": "CLM-1001", "text": "Work CLM-1001", "status": "done"},
    {"claim_id": "CLM-1002", "text": "Work CLM-1002", "status": "in_progress"},
    {"claim_id": "CLM-1003", "text": "Work CLM-1003", "status": "to_do"},
    {"claim_id": "CLM-1004", "text": "Work CLM-1004", "status": "handler"},
]


def new_run(client, cap=25):
    return client.post("/api/runs", json={"cap": cap}).json()["run_id"]


def start(client, run_id, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/start", json={"run_id": run_id})


def fail(client, claim_id="CLM-1001", error="Model timed out"):
    return client.post(f"/api/claims/{claim_id}/failure", json={"error": error})


def remaining(client, run_id):
    claims = client.get(f"/api/runs/{run_id}/remaining").json()
    return [claim["claim_id"] for claim in claims]


def test_no_run_yet(client):
    assert client.get("/api/runs/latest").json() is None


def test_todos_are_stored(client):
    run_id = new_run(client)
    client.post(f"/api/runs/{run_id}/todos", json={"todos": TODOS})
    run = client.get("/api/runs/latest").json()
    assert run["run_id"] == run_id
    assert run["todos"] == TODOS
    assert run["finished_at"] is None


def test_todo_status_must_be_known(client):
    run_id = new_run(client)
    todo = {"claim_id": "CLM-1001", "text": "Work it", "status": "skipped"}
    response = client.post(f"/api/runs/{run_id}/todos", json={"todos": [todo]})
    assert response.status_code == 422


def test_finish_run(client):
    run_id = new_run(client)
    run = client.post(f"/api/runs/{run_id}/finish", json={"summary": "All done."})
    assert run.json()["summary"] == "All done."
    assert run.json()["finished_at"]


def test_unknown_run(client):
    assert client.post("/api/runs/99/finish", json={"summary": "s"}).status_code == 404
    assert start(client, 99).status_code == 404


def test_cap_must_be_positive(client):
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422


def test_cap_refuses_a_new_claim(client):
    run_id = new_run(client, cap=1)
    assert start(client, run_id).status_code == 200
    assert start(client, run_id, "CLM-1002").status_code == 409
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting"


def test_a_retry_does_not_count_against_the_cap(client):
    run_id = new_run(client, cap=1)
    start(client, run_id)
    fail(client)
    assert start(client, run_id).json()["status"] == "in_progress"


def test_remaining_within_the_cap(client):
    run_id = new_run(client, cap=2)
    start(client, run_id)
    assert len(remaining(client, run_id)) == 24
    start(client, run_id, "CLM-1002")
    assert remaining(client, run_id) == []
    fail(client, "CLM-1002")
    assert remaining(client, run_id) == ["CLM-1002"]


def test_first_failure_goes_back_in_the_queue(client):
    run_id = new_run(client)
    start(client, run_id)
    client.post("/api/claims/CLM-1001/steps", json={"kind": "tool_call", "text": "a"})
    claim = fail(client).json()
    assert claim["status"] == "waiting"
    assert claim["attempts"] == 1
    start(client, run_id)
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [(s["kind"], s["text"]) for s in steps] == [
        ("tool_call", "a"),
        ("error", "Model timed out"),
    ]


def test_second_failure_is_left_for_a_handler(client):
    run_id = new_run(client)
    start(client, run_id)
    fail(client)
    start(client, run_id)
    claim = fail(client, error="Provider error").json()
    assert claim["status"] == "decided"
    assert claim["decision"] == "refer"
    assert claim["payout"] == 0
    assert claim["attempts"] == 2
    assert claim["reason"] == (
        "The agent could not finish this claim after 2 tries: Provider error."
        " A handler should decide it."
    )


@pytest.mark.parametrize("decided", [False, True])
def test_failure_needs_a_claim_in_progress(client, decided):
    if decided:
        start(client, new_run(client))
        client.post(
            "/api/claims/CLM-1001/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reason": "Not covered.",
                "policy_section": "9. General exclusions",
            },
        )
    assert fail(client).status_code == 409
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decision"] == ("decline" if decided else None)
