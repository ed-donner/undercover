"""CLI dispatch with the real API-backed agent and stub models."""

import httpx

from agent import cli, main
from agent.tests.stubs import scripted


def test_single_claim_command(api, monkeypatch, capsys):
    monkeypatch.setattr(main, "model", scripted)
    assert cli.main(["CLM-1001"]) == 0
    assert "CLM-1001: approve" in capsys.readouterr().out
    assert api.get("/api/claims/CLM-1001").json()["payment"]["amount"] == "420.00"
    assert cli.main(["CLM-1001"]) == 1
    assert "not waiting" in capsys.readouterr().err


def test_queue_order_threads_skip_and_continue(api, monkeypatch, capsys):
    for number in range(1004, 1026):
        api.post(
            f"/api/claims/CLM-{number}/start", json={"thread_id": "already-started"}
        )
    threads = []
    calls = []
    actual_run = main.run

    def run(claim, thread):
        calls.append(claim)
        threads.append(thread)
        if claim == "CLM-1002":
            raise RuntimeError("stub failure")
        return actual_run(claim, thread, scripted("0.00", "refer"))

    monkeypatch.setattr(cli, "run", run)
    assert cli.main([]) == 1
    assert calls == ["CLM-1001", "CLM-1002", "CLM-1003"]
    assert len(set(threads)) == 3
    captured = capsys.readouterr()
    assert "CLM-1002: failed" in captured.err
    assert "CLM-1003: refer" in captured.out
    assert api.get("/api/claims/CLM-1003").json()["state"] == "decided"


def test_empty_queue(api, capsys):
    for number in range(1001, 1026):
        api.post(f"/api/claims/CLM-{number}/start", json={"thread_id": "existing"})
    assert cli.main([]) == 0
    assert "No waiting claims" in capsys.readouterr().out


def test_unavailable_backend(monkeypatch, capsys):
    def unavailable():
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(cli, "backend", unavailable)
    assert cli.main([]) == 1
    assert "start the backend first" in capsys.readouterr().err
