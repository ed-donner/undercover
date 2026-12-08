from langchain_core.messages import AIMessage

from agent import api, main
from agent.__main__ import main as cli
from agent.attempt import attempt_claim
from agent.tests.conftest import call, decision, failing, new_run, stub

CLAIM = "/api/claims/CLM-1001"


def test_a_decided_claim():
    run_id = new_run()
    llm = stub(decision(420.0), AIMessage(content="Approved."))
    assert (
        attempt_claim("CLM-1001", run_id, llm) == "CLM-1001: approve $420.00 (decided)"
    )


def test_a_provider_failure_goes_back_in_the_queue():
    line = attempt_claim("CLM-1001", new_run(), failing())
    assert line == "CLM-1001: failed (RuntimeError: Provider error), back in the queue"
    claim = api.get(CLAIM)
    assert claim["status"] == "waiting"
    assert claim["attempts"] == 1
    steps = api.get(f"{CLAIM}/steps")
    assert steps[-1] == {
        **steps[-1],
        "kind": "error",
        "text": "RuntimeError: Provider error",
    }


def test_two_failures_leave_the_claim_for_a_handler():
    run_id = new_run()
    attempt_claim("CLM-1001", run_id, failing())
    line = attempt_claim("CLM-1001", run_id, failing())
    assert line == "CLM-1001: failed twice, left for a handler"
    claim = api.get(CLAIM)
    assert claim["status"] == "decided"
    assert claim["decision"] == "refer"


def test_no_decision_is_a_failure():
    line = attempt_claim("CLM-1001", new_run(), stub(AIMessage(content="Not sure.")))
    assert line.endswith("back in the queue")
    assert api.get(CLAIM)["decision"] is None


def test_a_runaway_agent_is_stopped(monkeypatch):
    monkeypatch.setattr(main, "MODEL_CALL_LIMIT", 2)
    replies = [call("get_claim", {"claim_id": "CLM-1001"}, str(n)) for n in range(5)]
    line = attempt_claim("CLM-1001", new_run(), stub(*replies))
    assert "ModelCallLimitExceededError" in line
    assert api.get(CLAIM)["status"] == "waiting"


def test_a_claim_that_cannot_start(monkeypatch):
    run_id = new_run(cap=1)
    attempt_claim("CLM-1002", run_id, stub(decision(0, "decline", "CLM-1002")))
    line = attempt_claim("CLM-1001", run_id, stub())
    assert line.startswith("CLM-1001: not started (HTTPStatusError")
    assert api.get(CLAIM)["status"] == "waiting"


def test_cli_retries_a_failed_claim(monkeypatch, capsys):
    replies = iter([failing(), stub(decision(420.0), AIMessage(content="Paid."))])
    monkeypatch.setattr(main, "model", lambda: next(replies))
    cli(["CLM-1001"])
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "CLM-1001: failed (RuntimeError: Provider error), back in the queue",
        "CLM-1001: approve $420.00 (decided)",
    ]


def test_cli_works_waiting_claims_in_order(monkeypatch):
    worked: list[str] = []

    def fake_attempt(claim_id, run_id):
        worked.append(claim_id)
        return attempt_claim(claim_id, run_id, stub(decision(0, "decline", claim_id)))

    monkeypatch.setattr("agent.__main__.attempt_claim", fake_attempt)
    cli(["CLM-1002"])
    cli([])
    assert worked[:3] == ["CLM-1002", "CLM-1001", "CLM-1003"]
    assert len(worked) == 25
