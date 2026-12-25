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


def test_http_failures_show_safe_endpoint_and_status(api, monkeypatch, capsys):
    request = httpx.Request(
        "GET", "http://user:password@testserver/api/policies/POL-2001?token=private"
    )
    response = httpx.Response(404, request=request, text="private response text")

    def failure(*args):
        response.raise_for_status()

    monkeypatch.setattr(cli, "run", failure)
    assert cli.main(["CLM-1001"]) == 1
    message = capsys.readouterr().err
    assert "GET /api/policies/POL-2001 returned HTTP 404" in message
    for secret in ("password", "private", "user:"):
        assert secret not in message
    monkeypatch.setattr(cli, "retry", failure)
    assert cli.main(["CLM-1001", "--retry"]) == 1
    assert "GET /api/policies/POL-2001 returned HTTP 404" in capsys.readouterr().err


def test_queue_skips_concurrent_reservation_and_continues(api, monkeypatch, capsys):
    for number in range(1003, 1026):
        api.post(f"/api/claims/CLM-{number}/start", json={"thread_id": "active"})
    original = main.run

    def racing_run(claim_id, thread_id):
        if claim_id == "CLM-1001":
            api.post("/api/claims/CLM-1001/start", json={"thread_id": "dashboard"})
        return original(claim_id, thread_id, scripted("0.00", "refer"))

    monkeypatch.setattr(cli, "run", racing_run)
    assert cli.main([]) == 0
    output = capsys.readouterr().out
    assert "CLM-1001: skipped (reserved by another caller)" in output
    assert "CLM-1002: refer" in output
    assert api.get("/api/claims/CLM-1001").json()["thread_id"] == "dashboard"
    assert len(api.get("/api/claims/CLM-1001/activity").json()) == 1


def test_single_claim_race_reports_not_waiting(api, monkeypatch, capsys):
    original = main.run

    def racing_run(claim_id, thread_id):
        api.post("/api/claims/CLM-1001/start", json={"thread_id": "dashboard"})
        return original(claim_id, thread_id, scripted())

    monkeypatch.setattr(cli, "run", racing_run)
    assert cli.main(["CLM-1001"]) == 1
    assert "no longer waiting" in capsys.readouterr().err
