import itertools
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import claim_agent, main, queue_agent
from agent.claim_agent import Report
from agent.main import Usage
from agent.queue_agent import Outcome, run_queue
from agent.tests.stubs import (
    StubModel,
    calls,
    claim_stub,
    decision,
    detective,
    endless,
    say,
    stub,
)

DOWN = RuntimeError("The model is down")


def listing() -> AIMessage:
    return calls(("list_waiting_claims", {}))


def plan(*claim_ids: str, status: str = "to_do") -> AIMessage:
    todos = [
        {"task": f"Decide {claim_id}", "status": status, "claim_id": claim_id}
        for claim_id in claim_ids
    ]
    todos.append({"task": "Check for missed claims", "status": status})
    return calls(("write_todos", {"todos": todos}))


def work(*claim_ids: str) -> AIMessage:
    return calls(("work_claims", {"claim_ids": list(claim_ids)}))


def declines(claim_id: str) -> StubModel:
    """A claim agent that declines its claim."""
    return claim_stub(decision("decline", 0), say(f"Declined {claim_id}."))


def latest(client: TestClient) -> dict[str, Any]:
    return client.get("/api/runs/latest").json()


def status(client: TestClient, claim_id: str) -> str:
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def oldest_waiting(client: TestClient) -> list[str]:
    claims = client.get("/api/claims").json()
    return [
        c["claim_id"]
        for c in sorted(claims, key=lambda c: (c["submitted_on"], c["claim_id"]))
    ]


@pytest.mark.usefixtures("client")
def test_the_queue_agent_has_three_tools_and_none_decides():
    run = queue_agent.Run(main.backend(), "run", 5)
    assert [t.name for t in run.tools()] == [
        "list_waiting_claims",
        "write_todos",
        "work_claims",
    ]


def test_listing_the_waiting_claims(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    client.post("/api/claims/CLM-1001/fail", json={"thread_id": "t", "reason": "Down."})
    client.post("/api/claims/CLM-1002/start")
    run = queue_agent.Run(main.backend(), "run", 5)
    lines = run.tools()[0].invoke({}).splitlines()
    assert (
        lines[0]
        == "24 claims are waiting. This run has worked 0 of its cap of 5 claims."
    )
    oldest = next(c for c in oldest_waiting(client) if c != "CLM-1002")
    assert lines[1].startswith(f"{oldest} | ")
    row = next(line for line in lines if line.startswith("CLM-1001"))
    assert row == (
        "CLM-1001 | trip_delay | $420.00 | submitted 2026-06-24 | failed once"
        " | Flight home canceled by the airline, rebooked the next morning"
    )


def test_the_to_do_list_is_stored_and_ticked(client: TestClient):
    seen: dict[str, str] = {}

    def claim_model(claim_id: str) -> StubModel:
        todos = latest(client)["todos"]
        seen[claim_id] = next(t["status"] for t in todos if t["claim_id"] == claim_id)
        return declines(claim_id)

    queue = stub(
        listing(),
        plan("CLM-1001", "CLM-1002"),
        work("CLM-1001", "CLM-1002"),
        plan("CLM-1001", "CLM-1002", status="done"),
        plan("CLM-1001", "CLM-1002"),
        say("Two claims declined."),
    )
    outcome = run_queue(2, queue, claim_model)
    assert seen == {"CLM-1001": "in_progress", "CLM-1002": "in_progress"}
    run = latest(client)
    assert [(t["claim_id"], t["status"]) for t in run["todos"]] == [
        ("CLM-1001", "done"),
        ("CLM-1002", "done"),
        (None, "to_do"),
    ]
    assert run["status"] == "finished"
    assert run["summary"] == outcome.summary == "Two claims declined."
    assert outcome.usage.model_calls == 6
    assert outcome.usage.tokens == 660
    assert outcome.usage.cost_usd == pytest.approx(0.0006)
    assert sorted(r.line for r in outcome.reports) == [
        "CLM-1001: decline",
        "CLM-1002: decline",
    ]


def test_the_cap_holds(client: TestClient):
    queue = stub(listing(), work("CLM-1001", "CLM-1002", "CLM-1003"), say("Done."))
    lines: list[str] = []
    original = queue_agent.Run.work_claims

    def spy(self: queue_agent.Run, claim_ids: list[str]) -> str:
        lines.append(original(self, claim_ids))
        return lines[-1]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(queue_agent.Run, "work_claims", spy)
        run_queue(2, queue, declines)
    assert lines == [
        "CLM-1001: decline\nCLM-1002: decline\n"
        "CLM-1003: refused, the run has reached its cap of 2 claims"
    ]
    statuses = [c["status"] for c in client.get("/api/claims").json()]
    assert statuses.count("decided") == 2
    assert statuses.count("waiting") == 23


def test_a_failed_claim_does_not_stop_the_run_and_fails_twice_for_a_handler(
    client: TestClient,
):
    def claim_model(claim_id: str) -> StubModel:
        if claim_id == "CLM-1002":
            return endless(itertools.repeat(DOWN))
        return declines(claim_id)

    queue = stub(
        listing(),
        plan("CLM-1001", "CLM-1002", "CLM-1003"),
        work("CLM-1001", "CLM-1002", "CLM-1003"),
        work("CLM-1002"),
        say("Two declined, one left for a handler."),
    )
    outcome = run_queue(3, queue, claim_model)
    assert outcome.status == "finished"
    assert status(client, "CLM-1001") == "decided"
    assert status(client, "CLM-1003") == "decided"
    assert status(client, "CLM-1002") == "needs_handler"
    lines = [r.line for r in outcome.reports]
    assert (
        "CLM-1002: failed (The run failed: The model is down),"
        " back in the queue for one more try" in lines
    )
    assert (
        lines[-1]
        == "CLM-1002: failed (The run failed: The model is down), left for a handler"
    )
    todos = {t["claim_id"]: t["status"] for t in latest(client)["todos"]}
    assert todos["CLM-1002"] == "for_handler"


def test_a_failed_claim_goes_back_and_is_tried_again(client: TestClient):
    attempts: dict[str, int] = {}

    def claim_model(claim_id: str) -> StubModel:
        attempts[claim_id] = attempts.get(claim_id, 0) + 1
        if claim_id == "CLM-1001" and attempts[claim_id] == 1:
            return endless(itertools.repeat(DOWN))
        return declines(claim_id)

    queue = stub(
        listing(), work("CLM-1001"), work("CLM-1001"), work("CLM-1002"), say("Done.")
    )
    run_queue(2, queue, claim_model)
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["failures"] == 1
    assert status(client, "CLM-1002") == "decided"


def test_the_check_sends_the_agent_back_for_missed_claims(client: TestClient):
    first, *rest = oldest_waiting(client)
    received: list[str] = []

    class Listening(StubModel):
        def _generate(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
            received.append(str(messages[-1].content))
            return super()._generate(messages, *args, **kwargs)

    queue = Listening(
        replies=iter([work(first), say("Done."), work(*rest[:2]), say("Done.")])
    )
    outcome = run_queue(3, queue, declines)
    assert outcome.status == "finished"
    assert received[2] == (
        f"Before you finish: {rest[0]}, {rest[1]} are still waiting and this run"
        " should work them. Hand them to work_claims, then finish."
    )
    worked = [r.claim_id for r in outcome.reports]
    assert worked[0] == first
    assert set(worked[1:]) == set(rest[:2])


def test_the_check_gives_up_after_two_nudges(client: TestClient):
    queue = stub(work("CLM-1001"), say("Done."), say("Done."), say("Done."))
    outcome = run_queue(3, queue, declines)
    assert outcome.status == "finished"
    assert [r.claim_id for r in outcome.reports] == ["CLM-1001"]


def test_claims_run_in_parallel_five_at_a_time(client: TestClient):
    lock = threading.Lock()
    active = peak = 0

    def busy() -> Iterator[AIMessage]:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.3)
        with lock:
            active -= 1
        yield detective("W3")
        yield decision("decline", 0)
        yield say("Declined.")

    claim_ids = [f"CLM-10{n:02d}" for n in range(1, 8)]
    queue = stub(work(*claim_ids), say("Done."))
    started = time.monotonic()
    run_queue(7, queue, lambda _: StubModel(replies=busy()))
    assert peak == queue_agent.PARALLEL_CLAIMS == 5
    assert time.monotonic() - started < 7 * 0.3
    assert all(status(client, c) == "decided" for c in claim_ids)


def test_no_claim_is_started_twice(client: TestClient):
    queue = stub(work("CLM-1001", "CLM-1001"), work("CLM-1001"), say("Done."))
    outcome = run_queue(1, queue, declines)
    assert [r.line for r in outcome.reports] == [
        "CLM-1001: decline",
        "CLM-1001: not started."
        " Refused: Claim CLM-1001 is not waiting, so it cannot start.",
    ]
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert sum(s["text"].startswith("record_decision:") for s in steps) == 1


def test_a_claim_agent_that_crashes_does_not_stop_the_run(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    def crash(claim_id: str, thread_id: str, llm: Any) -> Report:
        raise ConnectionError("The backend went away")

    monkeypatch.setattr(claim_agent, "run_claim", crash)
    outcome = run_queue(1, stub(work("CLM-1001"), *[say("Done.")] * 3), declines)
    assert outcome.reports[0].line == "CLM-1001: failed (The backend went away)"
    assert outcome.status == "finished"


def test_a_queue_agent_that_fails_leaves_the_run_failed(client: TestClient):
    queue = stub(work("CLM-1001"), DOWN, DOWN, DOWN)
    outcome = run_queue(1, queue, declines)
    assert outcome.status == "failed"
    run = latest(client)
    assert run["status"] == "failed"
    assert run["summary"] == "The run failed: The model is down"
    assert "in_progress" not in {c["status"] for c in client.get("/api/claims").json()}


def test_run_queue_starts_in_the_background(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    started: list[tuple[str, int]] = []
    monkeypatch.setattr(
        queue_agent, "work_queue", lambda run_id, cap: started.append((run_id, cap))
    )
    run = client.post("/api/runs/queue", json={"cap": 5}).json()
    assert run["status"] == "running"
    assert run["cap"] == 5
    assert started == [(run["run_id"], 5)]
    assert latest(client) == run


def test_a_second_start_is_refused_at_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """The run is recorded before the reply, so a second click can never start one."""
    started: list[str] = []
    monkeypatch.setattr(
        queue_agent, "work_queue", lambda run_id, cap: started.append(run_id)
    )
    assert client.post("/api/runs/queue", json={"cap": 5}).status_code == 200
    refused = client.post("/api/runs/queue", json={"cap": 5})
    assert refused.status_code == 409
    assert refused.json()["detail"] == "A run is already going."
    assert len(started) == 1


def declined(claim_id: str, cost_eur: float | None = 0.0021) -> Report:
    """A claim agent's report on a decline: 3 calls, 9,000 tokens in and 400 out."""
    return Report(
        claim_id,
        f"{claim_id}: decline",
        "decided",
        Usage(3, 9000, 400, 0.0023),
        12.34,
        cost_eur,
    )


def test_command_line_runs_one_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(cli, "run_claim", lambda c, t: declined(c))
    cli.main_cli(["agent", "CLM-1001"])
    assert capsys.readouterr().out == (
        "CLM-1001: decline (3 model calls, 9,000 tokens in, 400 out,"
        " 12.3 seconds, €0.0021)\n"
    )


@pytest.mark.parametrize(
    "args",
    [["CLM-1001", "CLM-1002"], ["--cap"], ["--cap", "0"], ["--cap", "x"], ["--help"]],
)
def test_command_line_usage(args: list[str]):
    with pytest.raises(SystemExit) as stopped:
        cli.main_cli(["agent", *args])
    assert stopped.value.code == cli.USAGE


def fake_run(cap: int, on_report: Any) -> Outcome:
    reports = [declined("CLM-1001"), declined("CLM-1002", 0.0019)]
    for report in reports:
        on_report(report)
    return Outcome(
        "finished", f"Capped at {cap}.", reports, Usage(4, 1500, 500, 0.0012)
    )


def test_command_line_runs_the_queue(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    monkeypatch.setattr(cli, "run_queue", fake_run)
    cli.main_cli(["agent", "--cap", "5"])
    out = capsys.readouterr().out
    assert out.startswith("Running the queue, capped at 5 claims.\n")
    assert "CLM-1002: decline (3 model calls, 9,000 tokens in, 400 out," in out
    assert "The run finished. Summary for the handlers:\nCapped at 5.\n" in out
    assert "Claim agents: 6 model calls, 18,000 tokens in, 800 out, €0.0040.\n" in out
    assert out.endswith(
        "Queue agent: 4 model calls, 1,500 tokens in, 500 out, billed $0.0012.\n"
    )
    cli.main_cli(["agent"])
    assert "capped at 25 claims" in capsys.readouterr().out


def test_command_line_when_a_cost_was_not_converted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    def unconverted(cap: int, on_report: Any) -> Outcome:
        return Outcome("finished", "Done.", [declined("CLM-1001", None)])

    monkeypatch.setattr(cli, "run_queue", unconverted)
    cli.main_cli(["agent", "--cap", "1"])
    assert (
        "Claim agents: 3 model calls, 9,000 tokens in, 400 out, cost not converted."
        in (capsys.readouterr().out)
    )


def test_command_line_with_an_empty_queue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(cli, "waiting_count", lambda: 0)
    cli.main_cli(["agent"])
    assert capsys.readouterr().out == "No claims are waiting.\n"
