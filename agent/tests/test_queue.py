from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import api, harness
from agent.tests.stubs import (
    BrokenModel,
    StubModel,
    claim,
    claim_models,
    decides,
    queue_script,
    script,
    tool_call,
)
from backend.main import app


def work(claim_id):
    return tool_call("work_claim", claim_id=claim_id)


def todos(*items):
    return tool_call(
        "write_todos",
        todos=[{"content": c, "status": s} for c, s in items],
    )


def latest_run():
    return TestClient(app).get("/api/runs/latest").json()


def run_context(cap, models):
    return harness.RunContext(0, cap, harness.claim_worker(models))


def states():
    return [c["state"] for c in api.list_claims()]


def test_a_run_keeps_its_todo_list():
    llm = queue_script(
        tool_call("list_waiting_claims"),
        todos(("CLM-1002", "to_do"), ("CLM-1001", "to_do")),
        todos(("CLM-1002", "in_progress"), ("CLM-1001", "to_do")),
        work("CLM-1002"),
        work("CLM-1001"),
        todos(("CLM-1002", "done"), ("CLM-1001", "done")),
    )
    models = claim_models(
        {"CLM-1001": [decides("CLM-1001")], "CLM-1002": [decides("CLM-1002")]}
    )
    assert harness.run_queue(2, llm, models) == "Summary of the run."
    run = latest_run()
    assert run["todos"] == [
        {"content": "CLM-1002", "status": "done"},
        {"content": "CLM-1001", "status": "done"},
    ]
    assert run["summary"] == "Summary of the run."
    assert claim("CLM-1001")["state"] == "decided"


def test_the_cap_leaves_the_rest_waiting():
    llm = queue_script(work("CLM-1001"), work("CLM-1002"), work("CLM-1003"))
    models = claim_models(
        {"CLM-1001": [decides("CLM-1001")], "CLM-1002": [decides("CLM-1002")]}
    )
    harness.run_queue(2, llm, models)
    assert states().count("waiting") == 23
    assert claim("CLM-1003")["steps"] == []


def test_the_cap_message():
    one = run_context(1, claim_models({"CLM-1001": [decides("CLM-1001")]}))
    one.work_claim(one, "CLM-1001")
    assert one.work_claim(one, "CLM-1002") == (
        "CLM-1002: not started, the run has reached its cap of 1"
    )


def test_a_failed_claim_does_not_stop_the_run_and_is_tried_again():
    llm = queue_script(work("CLM-1001"), work("CLM-1002"), work("CLM-1001"))
    models = claim_models(
        {
            "CLM-1001": [BrokenModel(messages=iter([])), decides("CLM-1001")],
            "CLM-1002": [decides("CLM-1002")],
        }
    )
    harness.run_queue(2, llm, models)
    first, second = claim("CLM-1001"), claim("CLM-1002")
    assert (first["state"], first["attempts"]) == ("decided", 1)
    assert "ConnectionError: provider unavailable" in first["steps"][0]["text"]
    assert second["state"] == "decided"


def test_a_claim_that_fails_twice_is_left_for_a_handler(capsys):
    llm = queue_script(work("CLM-1001"), work("CLM-1001"), work("CLM-1002"))
    broken = [BrokenModel(messages=iter([])), BrokenModel(messages=iter([]))]
    models = claim_models({"CLM-1001": broken, "CLM-1002": [decides("CLM-1002")]})
    harness.run_queue(2, llm, models)
    assert claim("CLM-1001")["state"] == "needs_handler"
    assert claim("CLM-1002")["state"] == "decided"
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith("back in the queue")
    assert lines[1].endswith("left for a handler")


def test_a_claim_agent_that_does_not_decide_is_released():
    unsure = StubModel(messages=iter([AIMessage(content="I am not sure.")]))
    one = run_context(1, claim_models({"CLM-1001": [unsure]}))
    one.work_claim(one, "CLM-1001")
    result = claim("CLM-1001")
    assert result["state"] == "waiting"
    assert "finished without a decision" in result["steps"][-1]["text"]


def test_missed_claims_are_worked_before_the_run_finishes():
    llm = StubModel(
        messages=iter(
            [
                work("CLM-1001"),
                AIMessage(content="Stopping early."),
                work("CLM-1002"),
                AIMessage(content="Both claims are done."),
            ]
        )
    )
    models = claim_models(
        {"CLM-1001": [decides("CLM-1001")], "CLM-1002": [decides("CLM-1002")]}
    )
    assert harness.run_queue(2, llm, models) == "Both claims are done."
    assert claim("CLM-1002")["state"] == "decided"
    assert latest_run()["summary"] == "Both claims are done."


def test_missed_claims_stop_after_the_extra_rounds():
    llm = StubModel(messages=iter([AIMessage(content="Nothing.") for _ in range(3)]))
    assert harness.run_queue(1, llm, claim_models({})) == "Nothing."
    assert states().count("waiting") == 25


def test_a_decided_claim_is_never_worked_again():
    one = run_context(2, claim_models({"CLM-1001": [decides("CLM-1001")]}))
    one.work_claim(one, "CLM-1001")
    assert one.work_claim(one, "CLM-1001") == "CLM-1001: not started, it is decided"
    assert claim("CLM-1001")["paid"] == 420.0


def test_a_failing_queue_agent_still_finishes_the_run():
    summary = harness.run_queue(1, BrokenModel(messages=iter([])), claim_models({}))
    assert summary.startswith("The run stopped early: ConnectionError")
    assert latest_run()["summary"] == summary


def test_cli_caps_the_run(monkeypatch):
    caps = []
    monkeypatch.setattr(cli, "run_queue", lambda cap, *_: caps.append(cap) or "Done.")
    cli.main(["--max", "5"])
    cli.main([])
    api.start_claim("CLM-1001")
    cli.main(["--max", "50"])
    assert caps == [5, 25, 24]


def test_cli_works_one_named_claim_and_retries_it(capsys):
    models = claim_models(
        {"CLM-1003": [BrokenModel(messages=iter([])), decides("CLM-1003", 100.0)]}
    )
    models_decline = claim_models(
        {
            "CLM-1004": [
                StubModel(messages=iter(script("CLM-1004", "decline", 0, False)))
            ]
        }
    )
    cli.main(["CLM-1004"], claim_model=models_decline)
    assert capsys.readouterr().out.splitlines() == ["CLM-1004: decline $0.00 (decided)"]
    cli.main(["CLM-1003"], claim_model=models)
    assert capsys.readouterr().out.splitlines()[1] == (
        "CLM-1003: approve $100.00 (decided)"
    )


def test_cli_with_nothing_waiting(monkeypatch, capsys):
    monkeypatch.setattr(cli.claims, "waiting", list)
    cli.main([])
    assert capsys.readouterr().out == "No claims are waiting.\n"
