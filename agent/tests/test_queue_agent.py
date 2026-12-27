import threading
import time
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent import claims, tools
from agent.tests.stub import call, calls, script


def summary(text="Worked the claims."):
    """A final reply. Each is a new message, as each reply from a model is."""
    return AIMessage(content=text)


@pytest.fixture
def stand_in(backend, monkeypatch):
    """Stand in for the claim agent: approve and pay $420, or fail as told."""
    worked = SimpleNamespace(fail={}, claims=[], active=0, most=0)
    lock = threading.Lock()

    def run_claim_agent(claim_id, thread_id, llm=None):
        with lock:
            worked.active += 1
            worked.most = max(worked.most, worked.active)
        worked.claims.append(claim_id)
        time.sleep(0.01)
        with lock:
            worked.active -= 1
        step = {"kind": "message", "text": "Worked by the stand-in."}
        backend.post(f"/api/claims/{claim_id}/steps", json=step)
        if worked.fail.get(claim_id, 0) > 0:
            worked.fail[claim_id] -= 1
            raise RuntimeError("Provider returned error")
        decision = {
            "decision": "approve",
            "payout": 420.0,
            "reason": "Covered.",
            "policy_section": "Section 3",
        }
        backend.post(f"/api/claims/{claim_id}/decision", json=decision)
        backend.post(f"/api/claims/{claim_id}/payment", json={"amount": 420.0})

    monkeypatch.setattr(claims, "run_claim_agent", run_claim_agent)
    return worked


def work(claim_id, call_id=None):
    return calls(call("work_claim", call_id or claim_id, claim_id=claim_id))


def todos(*items):
    todo_list = [{"content": content, "status": status} for content, status in items]
    return calls(call("write_todos", "todos", todos=todo_list))


def status(backend, claim_id):
    claim = backend.get(f"/api/claims/{claim_id}").json()
    return claim["status"], claim["failures"]


def test_the_to_do_list_and_summary_are_stored(backend, stand_in, capsys):
    stub = script(
        calls(call("list_waiting_claims", "list")),
        todos(("CLM-1001 Trip delay", "in_progress"), ("Check and summarize", "to_do")),
        work("CLM-1001"),
        todos(("CLM-1001 Trip delay", "done"), ("Check and summarize", "done")),
        summary(),
    )
    assert claims.run_queue(1, stub) == "Worked the claims."

    run = backend.get("/api/runs/current").json()
    assert run["max_claims"] == 1
    assert run["todos"] == [
        {"content": "CLM-1001 Trip delay", "status": "done"},
        {"content": "Check and summarize", "status": "done"},
    ]
    assert run["summary"] == "Worked the claims."
    assert run["finished_at"]
    assert capsys.readouterr().out == "CLM-1001  approve  $420.00  decided  paid\n"


def test_a_bad_to_do_list_is_answered_with_the_error(backend, stand_in):
    stub = script(todos(("CLM-1001", "skipped")), summary(), summary(), summary())
    claims.run_queue(1, stub)
    answer = stub.prompts[1][-1]
    assert answer.type == "tool"
    assert (
        "Input should be 'to_do', 'in_progress', 'done' or 'left_for_handler'"
        in answer.text
    )
    assert backend.get("/api/runs/current").json()["todos"] == []


def test_the_cap(backend, stand_in):
    stub = script(
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        summary(),
    )
    claims.run_queue(2, stub)
    assert stand_in.claims == ["CLM-1001", "CLM-1002"]
    assert status(backend, "CLM-1003") == ("waiting", 0)
    refusal = stub.prompts[3][-1]
    assert isinstance(refusal, ToolMessage)
    assert (refusal.status, refusal.text) == (
        "error",
        "CLM-1003 stays waiting: this run has reached its cap of 2 claims.",
    )


def test_a_failed_claim_does_not_stop_the_run(backend, stand_in):
    stand_in.fail["CLM-1003"] = 1
    stub = script(work("CLM-1003"), work("CLM-1004"), summary(), summary(), summary())
    assert claims.run_queue(2, stub) == "Worked the claims."
    assert status(backend, "CLM-1003") == ("waiting", 1)
    assert status(backend, "CLM-1004") == ("decided", 0)
    assert backend.get("/api/runs/current").json()["finished_at"]


def test_a_failed_claim_goes_back_in_the_queue_and_is_tried_again(backend, stand_in):
    stand_in.fail["CLM-1003"] = 1
    stub = script(work("CLM-1003", "1"), work("CLM-1003", "2"), summary())
    claims.run_queue(1, stub)
    assert stand_in.claims == ["CLM-1003", "CLM-1003"]
    assert status(backend, "CLM-1003") == ("decided", 1)
    steps = backend.get("/api/claims/CLM-1003/steps").json()
    assert [step["kind"] for step in steps] == ["message", "error", "message"]


def test_a_claim_that_fails_twice_is_left_for_a_handler(backend, stand_in, capsys):
    stand_in.fail["CLM-1003"] = 2
    stub = script(
        work("CLM-1003", "1"), work("CLM-1003", "2"), work("CLM-1003", "3"), summary()
    )
    claims.run_queue(1, stub)
    assert stand_in.claims == ["CLM-1003", "CLM-1003"]
    assert status(backend, "CLM-1003") == ("left_for_handler", 2)
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("  waiting")
    assert lines[1].endswith("  left_for_handler")
    assert lines[2] == "CLM-1003 is left for handler, not waiting"


def test_the_check_for_missed_claims(backend, stand_in):
    stub = script(
        work("CLM-1001"),
        AIMessage(content="Done early."),
        work("CLM-1002"),
        AIMessage(content="Two claims worked."),
    )
    assert claims.run_queue(2, stub) == "Two claims worked."
    reminder = stub.prompts[2][-1]
    assert isinstance(reminder, HumanMessage)
    assert reminder.text == (
        "Before you finish: the run has room for 1 more claims, and these are"
        " waiting: CLM-1002. Work them, keep your to-do list up to date, then"
        " write the summary."
    )
    assert status(backend, "CLM-1002") == ("decided", 0)


def test_the_check_names_a_claim_to_try_again(backend, stand_in):
    stand_in.fail["CLM-1003"] = 1
    stub = script(work("CLM-1003", "1"), summary(), work("CLM-1003", "2"), summary())
    claims.run_queue(1, stub)
    assert "need another try: CLM-1003." in stub.prompts[2][-1].text
    assert status(backend, "CLM-1003") == ("decided", 1)


def test_the_check_lets_the_agent_go_after_two_reminders(backend, stand_in):
    stub = script(
        work("CLM-1001"),
        AIMessage(content="First."),
        AIMessage(content="Second."),
        AIMessage(content="Third."),
    )
    assert claims.run_queue(2, stub) == "Third."
    reminders = [m for m in stub.prompts[-1] if isinstance(m, HumanMessage)][1:]
    assert len(reminders) == 2
    assert backend.get("/api/runs/current").json()["summary"] == "Third."


def test_claims_handed_over_together_are_worked_one_at_a_time(backend, stand_in):
    together = calls(
        call("work_claim", "1", claim_id="CLM-1001"),
        call("work_claim", "2", claim_id="CLM-1002"),
        call("work_claim", "3", claim_id="CLM-1003"),
    )
    claims.run_queue(2, script(together, summary()))
    assert stand_in.most == 1
    assert len(stand_in.claims) == 2
    statuses = [status(backend, f"CLM-100{n}")[0] for n in (1, 2, 3)]
    assert sorted(statuses) == ["decided", "decided", "waiting"]


def test_a_decided_claim_is_refused_and_does_not_count(backend, stand_in):
    backend.post("/api/claims/CLM-1001/start")
    backend.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "reason": "Not covered.",
            "policy_section": "Section 9",
        },
    )
    stub = script(work("CLM-1001"), work("CLM-1002"), summary())
    claims.run_queue(1, stub)
    refusal = stub.prompts[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert (refusal.status, refusal.text) == (
        "error",
        "CLM-1001 is decided, not waiting",
    )
    assert backend.get("/api/claims/CLM-1001/steps").json() == []
    assert stand_in.claims == ["CLM-1002"]


def test_the_queue_agent_has_only_its_three_tools(backend):
    backend.post("/api/claims/CLM-1001/start")
    names = [tool.name for tool in tools.QUEUE_TOOLS]
    assert names == ["list_waiting_claims", "write_todos", "work_claim"]

    listed = tools.list_waiting_claims.invoke({})
    assert len(listed) == 24
    assert listed[0] == {
        "claim_id": "CLM-1002",
        "claim_type": "baggage",
        "summary": "Suitcase lost on a connecting flight",
        "amount_claimed": 1150.0,
        "submitted_on": "2026-07-20",
        "failures": 0,
    }


def test_the_queue_agent_follows_its_instructions_from_the_api(backend, stand_in):
    stub = script(summary(), summary(), summary())
    claims.run_queue(1, stub)
    system, request = stub.prompts[0][:2]
    assert system.text == backend.get("/api/instructions").json()["queue"]
    assert request.text == "Work the queue. This run may work up to 1 claims."
