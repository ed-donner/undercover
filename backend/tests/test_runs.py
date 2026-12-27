import pytest

from backend.seed import seed

TODOS = [
    {"content": "CLM-1004 baggage delay", "status": "done"},
    {"content": "CLM-1001 trip delay", "status": "in_progress"},
]


def start(client, max_claims=5):
    return client.post("/api/runs", json={"max_claims": max_claims})


def test_no_run_before_the_first(client):
    response = client.get("/api/runs/current")
    assert response.status_code == 200
    assert response.json() is None


def test_start_a_run(client):
    run = start(client).json()
    assert run["max_claims"] == 5
    assert run["todos"] == []
    assert run["summary"] is None
    assert run["finished_at"] is None
    assert run["started_at"]
    assert client.get("/api/runs/current").json() == run


def test_the_current_run_is_the_latest(client):
    start(client, 5)
    latest = start(client, 2).json()
    assert client.get("/api/runs/current").json()["run_id"] == latest["run_id"]


@pytest.mark.parametrize("max_claims", [0, -1])
def test_a_run_needs_a_cap_of_at_least_one(client, max_claims):
    assert start(client, max_claims).status_code == 422


def test_update_the_to_do_list(client):
    run_id = start(client).json()["run_id"]
    run = client.put(f"/api/runs/{run_id}/todos", json={"todos": TODOS}).json()
    assert run["todos"] == TODOS
    assert client.get("/api/runs/current").json()["todos"] == TODOS
    replaced = [{"content": "CLM-1004 baggage delay", "status": "done"}]
    client.put(f"/api/runs/{run_id}/todos", json={"todos": replaced})
    assert client.get("/api/runs/current").json()["todos"] == replaced


def test_a_to_do_item_needs_a_known_status(client):
    run_id = start(client).json()["run_id"]
    todos = [{"content": "CLM-1004", "status": "skipped"}]
    response = client.put(f"/api/runs/{run_id}/todos", json={"todos": todos})
    assert response.status_code == 422


def test_finish_a_run_with_its_summary(client):
    run_id = start(client).json()["run_id"]
    run = client.post(
        f"/api/runs/{run_id}/finish", json={"summary": "Two claims worked."}
    ).json()
    assert run["summary"] == "Two claims worked."
    assert run["finished_at"]


def test_a_finished_run_cannot_change(client):
    run_id = start(client).json()["run_id"]
    client.post(f"/api/runs/{run_id}/finish", json={"summary": "Done."})
    again = client.post(f"/api/runs/{run_id}/finish", json={"summary": "Again."})
    assert again.status_code == 409
    assert again.json()["detail"] == f"Run {run_id} is finished"
    todos = client.put(f"/api/runs/{run_id}/todos", json={"todos": TODOS})
    assert todos.status_code == 409
    assert client.get("/api/runs/current").json()["summary"] == "Done."


def test_an_unknown_run(client):
    response = client.put("/api/runs/99/todos", json={"todos": TODOS})
    assert response.status_code == 404
    assert response.json()["detail"] == "Run 99 not found"
    assert client.post("/api/runs/99/finish", json={"summary": "x"}).status_code == 404


def test_a_reseed_clears_the_runs(client):
    start(client)
    seed()
    assert client.get("/api/runs/current").json() is None
