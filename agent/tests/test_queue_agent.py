import pytest
from langchain_core.messages import AIMessage

from agent import api
from agent.__main__ import main as cli
from agent.attempt import attempt_claim
from agent.queue_agent import STALE_CLAIM, work_queue
from agent.tests.conftest import call, decision, failing, new_run, stub


def work(claim_id):
    return call("work_claim", {"claim_id": claim_id}, claim_id)


def todo(claim_id, status):
    return {"claim_id": claim_id, "text": f"{claim_id}: trip delay", "status": status}


def claim(claim_id):
    return api.get(f"/api/claims/{claim_id}")


def statuses():
    return [c["status"] for c in api.get("/api/claims")]


@pytest.fixture
def claim_models(monkeypatch):
    """Script the claim agent's model for each claim; by default it approves."""
    scripts: dict[str, list] = {}

    def fake_attempt(claim_id, run_id):
        models = scripts.get(claim_id) or []
        default = stub(decision(420.0, claim_id=claim_id), AIMessage(content="Done."))
        return attempt_claim(claim_id, run_id, models.pop(0) if models else default)

    monkeypatch.setattr("agent.queue_tools.attempt_claim", fake_attempt)
    return scripts


def test_the_todo_list_and_summary_are_stored(claim_models):
    planned = [todo("CLM-1001", "to_do")]
    finished = [todo("CLM-1001", "done")]
    llm = stub(
        call("list_waiting_claims", {}),
        call("write_todos", {"todos": planned}),
        work("CLM-1001"),
        call("write_todos", {"todos": finished}),
        AIMessage(content="Worked 1 claim."),
    )
    assert work_queue(1, llm) == "Worked 1 claim."
    run = api.get("/api/runs/latest")
    assert run["todos"] == finished
    assert run["summary"] == "Worked 1 claim."
    assert run["finished_at"]


def test_a_bad_todo_goes_back_to_the_model(claim_models, capsys):
    bad = [{"claim_id": "CLM-1001", "text": "t", "status": "skipped"}]
    llm = stub(
        call("write_todos", {"todos": bad}), work("CLM-1001"), AIMessage(content=".")
    )
    work_queue(1, llm)
    assert "tool_result: write_todos: Error" in capsys.readouterr().out


def test_the_cap_leaves_the_rest_waiting(claim_models, capsys):
    llm = stub(
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        AIMessage(content="Worked 2 claims."),
    )
    work_queue(2, llm)
    assert "has reached its cap of 2 claims" in capsys.readouterr().out
    assert statuses().count("decided") == 2
    assert statuses().count("waiting") == 23
    assert claim("CLM-1003")["status"] == "waiting"


def test_a_failed_claim_is_tried_again(claim_models):
    claim_models["CLM-1001"] = [failing()]
    llm = stub(work("CLM-1001"), work("CLM-1001"), AIMessage(content="Done."))
    work_queue(1, llm)
    worked = claim("CLM-1001")
    assert worked["decision"] == "approve"
    assert worked["attempts"] == 1


def test_a_claim_that_fails_twice_is_left_and_the_run_goes_on(claim_models, capsys):
    claim_models["CLM-1001"] = [failing(), failing()]
    llm = stub(
        work("CLM-1001"),
        work("CLM-1002"),
        AIMessage(content="Done."),
        work("CLM-1001"),
        AIMessage(content="Done, with one claim left for a handler."),
    )
    work_queue(2, llm)
    assert claim("CLM-1002")["decision"] == "approve"
    assert claim("CLM-1001")["decision"] == "refer"
    out = capsys.readouterr().out
    assert "CLM-1001: failed twice, left for a handler" in out
    assert "check: Before you finish" in out


def test_missed_claims_are_worked_before_finishing(claim_models, capsys):
    llm = stub(
        work("CLM-1001"),
        AIMessage(content="Done."),
        work("CLM-1002"),
        AIMessage(content="Worked 2 claims."),
    )
    assert work_queue(2, llm) == "Worked 2 claims."
    assert "CLM-1002" in capsys.readouterr().out.split("check: ")[1]
    assert claim("CLM-1002")["status"] == "decided"


def test_the_check_gives_up_after_three_reminders(claim_models, capsys):
    llm = stub(*[AIMessage(content="Done.") for _ in range(4)])
    work_queue(1, llm)
    assert capsys.readouterr().out.count("check: ") == 3
    assert api.get("/api/runs/latest")["finished_at"]


def test_a_claim_left_in_progress_goes_back_in_the_queue(claim_models):
    api.post("/api/claims/CLM-1001/start", {"run_id": new_run()})
    work_queue(1, stub(work("CLM-1001"), AIMessage(content="Done.")))
    assert claim("CLM-1001")["decision"] == "approve"
    errors = [
        s["text"] for s in api.get("/api/claims/CLM-1001/steps") if s["kind"] == "error"
    ]
    assert errors == [STALE_CLAIM]


def test_cli_runs_the_queue_agent_with_a_cap(monkeypatch):
    caps: list[int] = []
    monkeypatch.setattr(
        "agent.__main__.work_queue", lambda cap: caps.append(cap) or "Done."
    )
    cli(["--cap", "5"])
    cli([])
    assert caps == [5, 25]


def test_cli_with_no_claims_waiting(monkeypatch, capsys):
    monkeypatch.setattr("agent.__main__.waiting_claims", lambda: [])
    cli([])
    assert capsys.readouterr().out == "No claims are waiting.\n"
