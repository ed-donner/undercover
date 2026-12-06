import runpy
import sys

import pytest
from langchain_core.messages import AIMessage

from agent import main
from agent.tests.conftest import script, stub


def test_work_queue_prints_each_claim_and_the_counts(capsys):
    model = stub(
        script("CLM-1001", "approve", 420.0),
        script("CLM-1002", "decline", 0),
        script("CLM-1003", "approve", 1350.0),
    )
    counts = main.work_queue(["CLM-1001", "CLM-1002", "CLM-1003"], model)
    assert counts == {"approve": 2, "decline": 1}
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  approve  $420.00",
        "CLM-1002  decline  $0.00",
        "CLM-1003  approve  $1,350.00  waiting for sign-off",
        "Worked 3 claims: 2 approve, 1 decline",
    ]


def test_a_failed_claim_does_not_stop_the_queue(monkeypatch, capsys):
    real_run = main.run
    model = stub(script("CLM-1002", "refer", 0))

    def run(claim_id, thread_id, llm=None):
        if claim_id == "CLM-1001":
            raise RuntimeError("model unavailable")
        return real_run(claim_id, thread_id, model)

    monkeypatch.setattr(main, "run", run)
    counts = main.work_queue(["CLM-1001", "CLM-1002"])
    assert counts == {"failed": 1, "refer": 1}
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  failed  model unavailable",
        "CLM-1002  refer  $0.00",
        "Worked 2 claims: 1 failed, 1 refer",
    ]


def test_a_claim_with_no_decision(capsys):
    main.work_queue(["CLM-1001"], stub([AIMessage(content="I am not sure.")]))
    assert capsys.readouterr().out.splitlines()[0] == "CLM-1001  no decision"


@pytest.fixture
def worked(monkeypatch):
    worked = []
    monkeypatch.setattr(main, "run", lambda claim_id, *_: worked.append(claim_id))
    return worked


def test_main_works_only_waiting_claims_in_order(backend, worked, monkeypatch):
    backend.post("/api/claims/CLM-1002/start")
    monkeypatch.setattr(sys, "argv", ["agent"])
    runpy.run_module("agent", run_name="__main__")
    assert worked[0] == "CLM-1001"
    assert "CLM-1002" not in worked
    assert len(worked) == 24
    assert worked == sorted(worked)


def test_main_works_one_claim(worked, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["agent", "CLM-1007"])
    runpy.run_module("agent", run_name="__main__")
    assert worked == ["CLM-1007"]
