import pytest
from fastapi.testclient import TestClient

from agent import __main__ as cli
from agent import main, tools
from backend.main import app


@pytest.fixture
def worked(client, monkeypatch):
    """Stand in for the claim agent: each run approves the claim for $1,150.00."""
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))
    runs = []

    def run(claim_id, thread_id, llm=None):
        runs.append((claim_id, thread_id))
        client.post(
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": "approve",
                "payout": 1150.0,
                "reason": "Covered.",
                "policy_section": "Section 5",
            },
        )

    monkeypatch.setattr(main, "run", run)
    return runs


def test_works_every_waiting_claim_in_queue_order(client, worked, capsys):
    client.post("/api/claims/CLM-1001/start")
    cli.main([])
    claim_ids = [claim_id for claim_id, _ in worked]
    assert claim_ids == [f"CLM-{n}" for n in range(1002, 1026)]
    assert len({thread_id for _, thread_id in worked}) == 24
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "CLM-1002  approve  $1,150.00  waiting_for_sign_off"
    assert len(lines) == 24


def test_works_one_claim(worked, capsys):
    cli.main(["CLM-1005"])
    assert [claim_id for claim_id, _ in worked] == ["CLM-1005"]
    assert worked[0][1].startswith("CLM-1005-")
    assert capsys.readouterr().out == (
        "CLM-1005  approve  $1,150.00  waiting_for_sign_off\n"
    )


def test_says_when_a_claim_has_no_decision(client, monkeypatch, capsys):
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "run", lambda claim_id, thread_id, llm=None: None)
    cli.main(["CLM-1003"])
    assert capsys.readouterr().out == (
        "CLM-1003  failed: The agent finished without recording a decision.  waiting\n"
    )
