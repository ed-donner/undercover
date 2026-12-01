import itertools
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from agent import __main__ as cli
from agent import claim_agent, main
from agent.claim_agent import Report, run_claim
from agent.tests.conftest import Backend
from agent.tests.stubs import (
    approve_and_pay,
    calls,
    decision,
    endless,
    pay,
    read,
    say,
    stub,
)
from backend.main import app


def steps(client: TestClient, claim_id: str) -> list[dict[str, Any]]:
    return client.get(f"/api/claims/{claim_id}/steps").json()


def test_the_tools_are_bound_to_the_claim():
    with main.backend() as client:
        tools = claim_agent.make_tools(client, "CLM-1001", "t1")
    assert [t.name for t in tools] == ["read_sections", "record_decision", "pay_claim"]
    assert all("claim_id" not in t.args for t in tools)


@pytest.mark.usefixtures("client")
def test_a_refused_read_goes_back_to_the_model():
    with main.backend() as client:
        tools = {t.name: t for t in claim_agent.make_tools(client, "CLM-1001", "t1")}
        refused = tools["read_sections"].invoke({"section_ids": ["W99"]})
    assert refused == "Refused: No section W99"


def test_the_first_message_holds_the_file_and_the_contents(client: TestClient):
    file = client.get("/api/claims/CLM-1001/file").json()
    message = claim_agent.first_message("CLM-1001", file)
    assert message.startswith("Decide claim CLM-1001. Its file:\n{")
    assert "\nW3 Trip Delay (suggested)\n" in message


def test_approve_and_pay(client: TestClient):
    report = run_claim("CLM-1001", "t1", stub(*approve_and_pay(420)))
    assert report == Report("CLM-1001", "CLM-1001: approve $420.00, paid", 4, 440)
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    assert [r["section_id"] for r in claim["sections_read"]] == ["W3", "M5"]

    recorded = steps(client, "CLM-1001")
    assert {s["thread_id"] for s in recorded} == {"t1"}
    assert recorded[0]["text"] == 'read_sections({"section_ids": ["W3", "M5"]})'
    assert recorded[1]["text"].startswith("read_sections: ## 3. Trip Delay")
    texts = [s["text"] for s in recorded]
    assert "record_decision: Recorded. The claim is decided." in texts
    assert "pay_claim: Paid $420.00." in texts
    assert recorded[-2]["text"] == "Paid."
    assert recorded[-1] | {"recorded_at": ""} == recorded[-1] | {
        "kind": "usage",
        "text": "4 model calls, 440 tokens",
        "recorded_at": "",
    }


def test_a_decision_and_its_payment_asked_together_run_in_order(client: TestClient):
    together = calls(
        (
            "record_decision",
            {
                "decision": "approve",
                "payout": 420,
                "calculation": "$420.00",
                "reason": "Covered.",
                "policy_section": "Section 3, Trip Delay",
            },
        ),
        ("pay_claim", {"amount": 420}),
    )
    report = run_claim("CLM-1001", "t1", stub(together, say("Done.")))
    assert report.line == "CLM-1001: approve $420.00, paid"
    results = [
        s["text"] for s in steps(client, "CLM-1001") if s["kind"] == "tool_result"
    ]
    assert results == [
        "record_decision: Recorded. The claim is decided.",
        "pay_claim: Paid $420.00.",
    ]


def test_a_payment_over_the_limit_is_held(client: TestClient):
    report = run_claim(
        "CLM-1003", "t1", stub(decision("approve", 2400), pay(2400), say("Held."))
    )
    assert report.line == "CLM-1003: approve $2,400.00, held for a handler's sign-off"
    assert client.get("/api/claims/CLM-1003").json()["payment"] is None
    assert any(
        "needs a handler's sign-off" in s["text"] for s in steps(client, "CLM-1003")
    )


def test_decline_refer_and_an_approval_not_paid(client: TestClient):
    declined = run_claim("CLM-1002", "t1", stub(decision("decline", 0), say("No.")))
    assert declined.line == "CLM-1002: decline"
    referred = run_claim(
        "CLM-1004",
        "t2",
        stub(decision("refer", 0, "The police report is missing."), say("Referred.")),
    )
    assert referred.line == "CLM-1004: refer. The police report is missing."
    unpaid = run_claim("CLM-1001", "t3", stub(decision("approve", 420), say("Done.")))
    assert unpaid.line == "CLM-1001: approve $420.00, not paid"


def test_the_model_is_retried_after_a_failure(client: TestClient):
    model = stub(RuntimeError("The provider timed out"), *approve_and_pay(420))
    assert run_claim("CLM-1001", "t1", model).line == "CLM-1001: approve $420.00, paid"
    assert client.get("/api/claims/CLM-1001").json()["failures"] == 0


def test_a_model_that_keeps_failing_sends_the_claim_back(client: TestClient):
    model = endless(itertools.repeat(RuntimeError("The model is down")))
    report = run_claim("CLM-1001", "t1", model)
    assert report.line == (
        "CLM-1001: failed (The run failed: The model is down),"
        " back in the queue for one more try"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["failures"] == 1
    error = [s for s in steps(client, "CLM-1001") if s["kind"] == "error"][-1]
    assert error["text"].startswith("The run failed: The model is down")


def test_no_decision_sends_the_claim_back(client: TestClient):
    report = run_claim("CLM-1001", "t1", stub(say("Not sure.")))
    assert report.line.startswith(f"CLM-1001: failed ({claim_agent.NO_DECISION})")
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_a_second_failure_leaves_the_claim_for_a_handler(client: TestClient):
    run_claim("CLM-1001", "t1", stub(say("Not sure.")))
    report = run_claim("CLM-1001", "t2", stub(say("Still not sure.")))
    assert report.line.endswith("left for a handler")
    assert client.get("/api/claims/CLM-1001").json()["status"] == "needs_handler"


def test_a_failure_after_the_decision_keeps_the_decision(client: TestClient):
    model = stub(
        decision("refer", 0, "Needs a person."),
        RuntimeError("Down"),
        RuntimeError("Down"),
        RuntimeError("Down"),
    )
    assert run_claim("CLM-1001", "t1", model).line == "CLM-1001: refer. Needs a person."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["failures"] == 0


def test_the_call_limit_stops_an_agent_going_round(client: TestClient):
    report = run_claim("CLM-1001", "t1", endless(itertools.repeat(read("W3"))))
    assert "failed (The run failed:" in report.line
    assert report.model_calls == claim_agent.CALL_LIMIT
    assert client.get("/api/claims/CLM-1001").json()["failures"] == 1


def test_a_claim_that_is_not_waiting_is_not_started(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    report = run_claim("CLM-1001", "t1", stub())
    assert report.line == (
        "CLM-1001: not started."
        " Refused: Claim CLM-1001 is not waiting, so it cannot start."
    )


class FlakyBackend(Backend):
    """The backend, but the first read of sections fails with a 503."""

    failed = False

    def post(self, url: Any, *args: Any, **kwargs: Any) -> httpx2.Response:  # type: ignore[override]
        if str(url).endswith("/sections") and not FlakyBackend.failed:
            FlakyBackend.failed = True
            return httpx2.Response(503)
        return super().post(url, *args, **kwargs)


def test_a_failed_tool_call_is_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(FlakyBackend, "failed", False)
    monkeypatch.setattr(main, "backend", lambda: FlakyBackend(app))
    assert run_claim("CLM-1001", "t1", stub(*approve_and_pay(420))).line.endswith(
        "paid"
    )
    assert FlakyBackend.failed
    assert len(client.get("/api/claims/CLM-1001").json()["sections_read"]) == 2


def test_run_agent_starts_the_claim_agent(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    started: list[tuple[str, str]] = []
    monkeypatch.setattr(claim_agent, "run_claim", lambda c, t: started.append((c, t)))
    thread_id = client.post("/api/claims/CLM-1001/run").json()["thread_id"]
    assert started == [("CLM-1001", thread_id)]
    client.post("/api/claims/CLM-1001/start")
    assert client.post("/api/claims/CLM-1001/run").status_code == 409


def test_the_model(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    assert default.max_retries == 0
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_command_line_runs_one_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(
        cli, "run_claim", lambda c, t: Report(c, f"{c}: decline", 3, 1500)
    )
    cli.main_cli(["agent", "CLM-1001"])
    assert (
        capsys.readouterr().out == "CLM-1001: decline (3 model calls, 1,500 tokens)\n"
    )
    with pytest.raises(SystemExit):
        cli.main_cli(["agent", "CLM-1001", "CLM-1002"])


def test_command_line_runs_the_queue(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    monkeypatch.setattr(cli, "run_claim", lambda c, t: Report(c, f"{c}: decline"))
    cli.main_cli(["agent"])
    out = capsys.readouterr().out
    assert out.startswith("[1/25] CLM-1001: decline (0 model calls, 0 tokens)\n")
    monkeypatch.setattr(cli, "waiting_claims", list)
    cli.main_cli(["agent"])
    assert capsys.readouterr().out == "No claims are waiting.\n"


def test_unused_stub_helpers_still_build_tool_calls():
    assert (
        calls(("pay_claim", {"amount": 1}), ("pay_claim", {"amount": 2})).tool_calls[1][
            "id"
        ]
        == "call-pay_claim-1"
    )
