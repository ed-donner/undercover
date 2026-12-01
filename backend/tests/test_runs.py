import threading
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import main
from backend.db import RESTARTED, connect


def at_once(count: int, action: Callable[[], Any]) -> list[int]:
    """Run an action on several threads at the same moment; return the statuses."""
    barrier = threading.Barrier(count)
    statuses: list[int] = []

    def worker() -> None:
        barrier.wait()
        try:
            action()
            statuses.append(200)
        except HTTPException as error:
            statuses.append(error.status_code)

    threads = [threading.Thread(target=worker) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(statuses)


APPROVE = main.Decision(
    decision="approve",
    payout=420,
    calculation="$420.00",
    reason="Covered.",
    policy_section="Section 3, Trip Delay",
)


@pytest.mark.usefixtures("client")
def test_a_claim_starts_only_once_when_started_at_once():
    assert at_once(10, lambda: main.start_claim("CLM-1001")) == [200] + [409] * 9


@pytest.mark.usefixtures("client")
def test_a_claim_is_decided_and_paid_only_once_when_tried_at_once():
    main.start_claim("CLM-1001")
    assert at_once(2, lambda: main.record_decision("CLM-1001", APPROVE)) == [200, 409]
    payment = main.Payment(amount=420)
    assert at_once(2, lambda: main.pay_claim("CLM-1001", payment)) == [200, 409]


@pytest.mark.usefixtures("client")
def test_a_second_record_is_refused_not_an_error():
    with connect() as db:
        main.insert_once(
            db, "INSERT INTO payments VALUES ('CLM-1001', 100, 'now')", (), "Paid."
        )
        with pytest.raises(HTTPException) as refused:
            main.insert_once(
                db, "INSERT INTO payments VALUES ('CLM-1001', 100, 'now')", (), "Paid."
            )
    assert refused.value.status_code == 409


def start(client: TestClient, cap: int = 5) -> dict[str, Any]:
    response = client.post("/api/runs", json={"cap": cap})
    assert response.status_code == 200, response.text
    return response.json()


def test_no_run_yet(client: TestClient):
    assert client.get("/api/runs/latest").json() is None


def test_start_a_run(client: TestClient):
    run = start(client)
    assert run["cap"] == 5
    assert run["status"] == "running"
    assert run["todos"] == []
    assert run["finished_at"] is None
    assert client.get("/api/runs/latest").json() == run


def test_a_run_needs_a_cap_of_at_least_one(client: TestClient):
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422


def test_only_one_run_at_a_time(client: TestClient):
    start(client)
    assert client.post("/api/runs", json={"cap": 5}).status_code == 409


TODOS = [
    {"task": "Decide CLM-1001", "status": "done", "claim_id": "CLM-1001"},
    {"task": "Decide CLM-1002", "status": "in_progress", "claim_id": "CLM-1002"},
    {"task": "Decide CLM-1003", "status": "for_handler", "claim_id": "CLM-1003"},
    {"task": "Check for missed claims", "status": "to_do", "claim_id": None},
]


def test_the_to_do_list_is_stored(client: TestClient):
    run_id = start(client)["run_id"]
    response = client.put(f"/api/runs/{run_id}/todos", json={"todos": TODOS})
    assert response.json()["todos"] == TODOS
    assert client.get("/api/runs/latest").json()["todos"] == TODOS


def test_a_to_do_item_needs_a_known_status(client: TestClient):
    run_id = start(client)["run_id"]
    item = {"task": "Decide CLM-1001", "status": "finished", "claim_id": "CLM-1001"}
    response = client.put(f"/api/runs/{run_id}/todos", json={"todos": [item]})
    assert response.status_code == 422


def test_unknown_run(client: TestClient):
    assert client.put("/api/runs/nope/todos", json={"todos": []}).status_code == 404
    finish = {"status": "finished", "summary": ""}
    assert client.post("/api/runs/nope/finish", json=finish).status_code == 404


def test_finish_a_run(client: TestClient):
    run_id = start(client)["run_id"]
    response = client.post(
        f"/api/runs/{run_id}/finish",
        json={"status": "finished", "summary": "Five claims decided."},
    )
    run = response.json()
    assert run["status"] == "finished"
    assert run["summary"] == "Five claims decided."
    assert run["finished_at"] is not None
    start(client)


def test_a_run_left_going_fails_on_start_up(client: TestClient):
    start(client)
    with TestClient(main.app) as restarted:
        run = restarted.get("/api/runs/latest").json()
    assert run["status"] == "failed"
    assert run["summary"] == RESTARTED


def test_a_restart_does_not_count_as_a_failure(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    with TestClient(main.app) as restarted:
        claim = restarted.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 0


def test_reset_the_data(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    client.post("/api/claims/CLM-1001/fail", json={"thread_id": "t", "reason": "Down."})
    client.post("/api/claims/CLM-1002/start")
    client.post(
        "/api/claims/CLM-1002/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "calculation": "",
            "reason": "",
            "policy_section": "",
        },
    )
    run_id = start(client)["run_id"]
    client.post(
        f"/api/runs/{run_id}/finish", json={"status": "finished", "summary": ""}
    )

    assert client.post("/api/reset").json() == {"claims": 25}
    claims = client.get("/api/claims").json()
    assert {c["status"] for c in claims} == {"waiting"}
    assert {c["failures"] for c in claims} == {0}
    assert client.get("/api/claims/CLM-1002").json()["decision"] is None
    assert client.get("/api/claims/CLM-1001/steps").json() == []
    assert client.get("/api/runs/latest").json() is None


def test_no_reset_while_the_agent_is_working(client: TestClient):
    run_id = start(client)["run_id"]
    refused = client.post("/api/reset")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "A run is already going."
    client.post(
        f"/api/runs/{run_id}/finish", json={"status": "finished", "summary": ""}
    )

    client.post("/api/claims/CLM-1001/start")
    refused = client.post("/api/reset")
    assert refused.status_code == 409
    assert "working on a claim" in refused.json()["detail"]
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"
