import pytest

from agent import __main__ as cli
from agent import api, claims


@pytest.fixture
def runs(backend, monkeypatch):
    """Stand in for the queue agent: record each run's cap."""
    caps = []

    def run_queue(max_claims):
        caps.append(max_claims)
        return "Worked the claims."

    monkeypatch.setattr(claims, "run_queue", run_queue)
    return caps


@pytest.fixture
def worked(backend, monkeypatch):
    """Stand in for the claim agent: each run approves the claim for $1,150.00."""
    claim_ids = []

    def run_claim_agent(claim_id, thread_id, llm=None):
        claim_ids.append(claim_id)
        backend.post(
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": "approve",
                "payout": 1150.0,
                "reason": "Covered.",
                "policy_section": "Section 5",
            },
        )

    monkeypatch.setattr(claims, "run_claim_agent", run_claim_agent)
    return claim_ids


def test_a_run_capped_at_a_number_of_claims(runs, capsys):
    cli.main(["--max", "2"])
    assert runs == [2]
    assert capsys.readouterr().out == "\nWorked the claims.\n"


def test_a_run_with_no_cap_is_capped_at_the_waiting_claims(backend, runs):
    backend.post("/api/claims/CLM-1001/start")
    cli.main([])
    assert runs == [24]


def test_works_one_claim_with_no_run(backend, runs, worked, capsys):
    cli.main(["CLM-1005"])
    assert worked == ["CLM-1005"]
    assert runs == []
    assert backend.get("/api/runs/current").json() is None
    assert capsys.readouterr().out == (
        "CLM-1005  approve  $1,150.00  waiting_for_sign_off\n"
    )


def test_says_when_one_claim_has_no_decision(backend, monkeypatch, capsys):
    monkeypatch.setattr(claims, "run_claim_agent", lambda *args: None)
    cli.main(["CLM-1003"])
    assert capsys.readouterr().out == (
        "CLM-1003  failed: The agent finished without recording a decision.  waiting\n"
    )


def test_says_why_one_claim_cannot_be_started(backend, worked):
    backend.post("/api/claims/CLM-1001/start")
    with pytest.raises(SystemExit) as stopped:
        cli.main(["CLM-1001"])
    assert stopped.value.code == "CLM-1001 is in progress, not waiting"
    assert worked == []


def test_starts_no_run_when_nothing_is_waiting(runs, monkeypatch, capsys):
    monkeypatch.setattr(api, "waiting_claims", list)
    cli.main(["--max", "5"])
    assert runs == []
    assert capsys.readouterr().out == "No claims are waiting.\n"


@pytest.mark.parametrize(
    ("argv", "error"),
    [
        (["CLM-1001", "--max", "2"], "give a claim id or --max, not both"),
        (["--max", "0"], "--max must be at least 1"),
    ],
)
def test_refuses_what_it_cannot_do(runs, capsys, argv, error):
    with pytest.raises(SystemExit):
        cli.main(argv)
    assert error in capsys.readouterr().err
    assert runs == []
