import json
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from agent import main, queue, tools
from agent.tests.stub import call, calls, script
from backend.main import app


def summary(text="Worked the claims."):
    """A final reply. Each is a new message, as each reply from a model is."""
    return AIMessage(content=text)


@pytest.fixture
def claims(client, monkeypatch):
    """Stand in for the claim agent: approve and pay $420, or fail as told."""
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)
    stand_in = SimpleNamespace(fail={}, worked=[], active=0, most=0)
    lock = threading.Lock()

    def run(claim_id, thread_id, llm=None):
        with lock:
            stand_in.active += 1
            stand_in.most = max(stand_in.most, stand_in.active)
        stand_in.worked.append(claim_id)
        time.sleep(0.01)
        with lock:
            stand_in.active -= 1
        step = {"kind": "message", "text": "Worked by the stand-in."}
        client.post(f"/api/claims/{claim_id}/steps", json=step)
        if stand_in.fail.get(claim_id, 0) > 0:
            stand_in.fail[claim_id] -= 1
            raise RuntimeError("Provider returned error")
        decision = {
            "decision": "approve",
            "payout": 420.0,
            "reason": "Covered.",
            "policy_section": "Section 3",
        }
        client.post(f"/api/claims/{claim_id}/decision", json=decision)
        client.post(f"/api/claims/{claim_id}/payment", json={"amount": 420.0})

    monkeypatch.setattr(main, "run", run)
    return stand_in


def work(claim_id, call_id=None):
    return calls(call("work_claim", call_id or claim_id, claim_id=claim_id))


def todos(*items):
    todo_list = [{"content": content, "status": status} for content, status in items]
    return calls(call("write_todos", "todos", todos=todo_list))


def status(client, claim_id):
    claim = client.get(f"/api/claims/{claim_id}").json()
    return claim["status"], claim["failures"]


def test_the_to_do_list_and_summary_are_stored(client, claims, capsys):
    stub = script(
        calls(call("list_waiting_claims", "list")),
        todos(("CLM-1001 Trip delay", "in_progress"), ("Check and summarize", "to_do")),
        work("CLM-1001"),
        todos(("CLM-1001 Trip delay", "done"), ("Check and summarize", "done")),
        summary(),
    )
    assert queue.run_queue(1, stub) == "Worked the claims."

    run = client.get("/api/runs/current").json()
    assert run["max_claims"] == 1
    assert run["todos"] == [
        {"content": "CLM-1001 Trip delay", "status": "done"},
        {"content": "Check and summarize", "status": "done"},
    ]
    assert run["summary"] == "Worked the claims."
    assert run["finished_at"]
    assert capsys.readouterr().out == "CLM-1001  approve  $420.00  decided  paid\n"


def test_a_bad_to_do_list_is_answered_with_the_error(client, claims):
    stub = script(todos(("CLM-1001", "skipped")), summary(), summary(), summary())
    queue.run_queue(1, stub)
    answer = stub.prompts[1][-1]
    assert answer.type == "tool"
    assert (
        "Input should be 'to_do', 'in_progress', 'done' or 'left_for_handler'"
        in answer.text
    )
    assert client.get("/api/runs/current").json()["todos"] == []


def test_the_cap(client, claims):
    stub = script(
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        summary(),
    )
    queue.run_queue(2, stub)
    assert claims.worked == ["CLM-1001", "CLM-1002"]
    assert status(client, "CLM-1003") == ("waiting", 0)
    refusal = stub.prompts[3][-1].text
    assert refusal == (
        "CLM-1003  not started: this run has reached its cap of 2 claims,"
        " so the claim stays waiting"
    )


def test_a_failed_claim_does_not_stop_the_run(client, claims):
    claims.fail["CLM-1003"] = 1
    stub = script(work("CLM-1003"), work("CLM-1004"), summary(), summary(), summary())
    assert queue.run_queue(2, stub) == "Worked the claims."
    assert status(client, "CLM-1003") == ("waiting", 1)
    assert status(client, "CLM-1004") == ("decided", 0)
    assert client.get("/api/runs/current").json()["finished_at"]


def test_a_failed_claim_goes_back_in_the_queue_and_is_tried_again(client, claims):
    claims.fail["CLM-1003"] = 1
    stub = script(work("CLM-1003", "1"), work("CLM-1003", "2"), summary())
    queue.run_queue(1, stub)
    assert claims.worked == ["CLM-1003", "CLM-1003"]
    assert status(client, "CLM-1003") == ("decided", 1)
    steps = client.get("/api/claims/CLM-1003/steps").json()
    assert [step["kind"] for step in steps] == ["message", "error", "message"]


def test_a_claim_that_fails_twice_is_left_for_a_handler(client, claims, capsys):
    claims.fail["CLM-1003"] = 2
    stub = script(
        work("CLM-1003", "1"), work("CLM-1003", "2"), work("CLM-1003", "3"), summary()
    )
    queue.run_queue(1, stub)
    assert claims.worked == ["CLM-1003", "CLM-1003"]
    assert status(client, "CLM-1003") == ("left_for_handler", 2)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("  waiting")
    assert lines[1].endswith("  left_for_handler")
    assert lines[2] == (
        "CLM-1003  not started: CLM-1003 is left for handler, not waiting"
    )


def test_the_check_for_missed_claims(client, claims):
    stub = script(
        work("CLM-1001"),
        AIMessage(content="Done early."),
        work("CLM-1002"),
        AIMessage(content="Two claims worked."),
    )
    assert queue.run_queue(2, stub) == "Two claims worked."
    reminder = stub.prompts[2][-1]
    assert isinstance(reminder, HumanMessage)
    assert reminder.text == (
        "Before you finish: the run has room for 1 more claims, and these are"
        " waiting: CLM-1002. Work them, keep your to-do list up to date, then"
        " write the summary."
    )
    assert status(client, "CLM-1002") == ("decided", 0)


def test_the_check_names_a_claim_to_try_again(client, claims):
    claims.fail["CLM-1003"] = 1
    stub = script(work("CLM-1003", "1"), summary(), work("CLM-1003", "2"), summary())
    queue.run_queue(1, stub)
    assert "need another try: CLM-1003." in stub.prompts[2][-1].text
    assert status(client, "CLM-1003") == ("decided", 1)


def test_the_check_lets_the_agent_go_after_two_reminders(client, claims):
    stub = script(
        work("CLM-1001"),
        AIMessage(content="First."),
        AIMessage(content="Second."),
        AIMessage(content="Third."),
    )
    assert queue.run_queue(2, stub) == "Third."
    reminders = [m for m in stub.prompts[-1] if isinstance(m, HumanMessage)][1:]
    assert len(reminders) == 2
    assert client.get("/api/runs/current").json()["summary"] == "Third."


def test_claims_handed_over_together_are_worked_one_at_a_time(client, claims):
    together = calls(
        call("work_claim", "1", claim_id="CLM-1001"),
        call("work_claim", "2", claim_id="CLM-1002"),
        call("work_claim", "3", claim_id="CLM-1003"),
    )
    queue.run_queue(2, script(together, summary()))
    assert claims.most == 1
    assert len(claims.worked) == 2
    statuses = [status(client, f"CLM-100{n}")[0] for n in (1, 2, 3)]
    assert sorted(statuses) == ["decided", "decided", "waiting"]


def test_a_decided_claim_is_refused_and_does_not_count(client, claims):
    client.post("/api/claims/CLM-1001/start")
    client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    stub = script(work("CLM-1001"), work("CLM-1002"), summary())
    queue.run_queue(1, stub)
    assert stub.prompts[1][-1].text == (
        "CLM-1001  not started: CLM-1001 is decided, not waiting"
    )
    assert client.get("/api/claims/CLM-1001/steps").json() == []
    assert claims.worked == ["CLM-1002"]


def test_the_queue_agent_has_only_its_three_tools(client, claims):
    client.post("/api/claims/CLM-1001/start")
    run = queue.Run(run_id=1, max_claims=5)
    names = [t.name for t in queue.queue_tools(run)]
    assert names == ["list_waiting_claims", "write_todos", "work_claim"]

    listed = json.loads(queue.queue_tools(run)[0].invoke({}))
    assert len(listed) == 24
    assert listed[0] == {
        "claim_id": "CLM-1002",
        "claim_type": "baggage",
        "summary": "Suitcase lost on a connecting flight",
        "amount_claimed": 1150.0,
        "submitted_on": "2026-07-20",
        "failures": 0,
    }


def test_the_queue_agent_follows_its_instructions_from_the_api(client, claims):
    stub = script(summary(), summary(), summary())
    queue.run_queue(1, stub)
    system, request = stub.prompts[0][:2]
    assert system.text == client.get("/api/instructions").json()["queue"]
    assert request.text == "Work the queue. This run may work up to 1 claims."
