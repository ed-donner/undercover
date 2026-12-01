import itertools
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from agent import claim_agent, main
from agent.claim_agent import run_claim
from agent.tests.conftest import Backend
from agent.tests.stubs import (
    StubModel,
    approve_and_pay,
    calls,
    claim_stub,
    decision,
    detective,
    endless,
    pay,
    read,
    say,
    stub,
)
from backend.main import app


def steps(client: TestClient, claim_id: str) -> list[dict[str, Any]]:
    return client.get(f"/api/claims/{claim_id}/steps").json()


def read_ids(client: TestClient, claim_id: str) -> list[str]:
    claim = client.get(f"/api/claims/{claim_id}").json()
    return [r["section_id"] for r in claim["sections_read"]]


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


def test_the_first_message_holds_the_file_and_the_chosen_sections(
    client: TestClient,
):
    file = client.get("/api/claims/CLM-1001/file").json()
    sections = client.get("/api/sections").json()
    chosen = [s for s in sections if s["section_id"] in {"W3", "M5"}]
    message = claim_agent.first_message("CLM-1001", file, chosen, sections)
    assert message.startswith("Decide claim CLM-1001. Its file:\n{")
    assert '"contents"' not in message
    assert "The sections chosen for this claim:\n\n## 3. Trip Delay" in message
    assert "## 5. Documents and document requests" in message
    others = message.split("which you can read with read_sections:\n")[1]
    assert "W9 General exclusions" in others.splitlines()
    assert "W3 Trip Delay" not in others.splitlines()


def test_approve_and_pay(client: TestClient):
    report = run_claim("CLM-1001", "t1", claim_stub(*approve_and_pay(420)))
    assert report.line == "CLM-1001: approve $420.00, paid"
    assert report.status == "decided"
    usage = report.usage
    assert (usage.model_calls, usage.input_tokens, usage.output_tokens) == (4, 400, 40)
    assert usage.cost_usd == pytest.approx(0.0004)
    assert report.cost_eur == pytest.approx(0.0004 / 1.0894, abs=1e-8)
    assert 0 < report.seconds < 30
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    assert read_ids(client, "CLM-1001") == ["W3", "M5"]

    recorded = steps(client, "CLM-1001")
    assert {s["thread_id"] for s in recorded} == {"t1"}
    assert recorded[0]["kind"] == "detective"
    assert recorded[0]["text"] == "Chose the sections W3, M5."
    assert recorded[1]["text"].startswith("record_decision(")
    texts = [s["text"] for s in recorded]
    assert "record_decision: Recorded. The claim is decided." in texts
    assert "pay_claim: Paid $420.00." in texts
    assert recorded[-2]["text"] == "Paid."
    assert recorded[-1]["kind"] == "usage"
    assert recorded[-1]["text"].startswith("4 model calls, 400 tokens in, 40 out,")
    assert recorded[-1]["text"].endswith(" seconds, €0.0004")

    result = client.get("/api/results").json()[0]
    assert result["claim_id"] == "CLM-1001"
    assert result["seconds"] == pytest.approx(report.seconds, abs=0.001)
    assert (result["input_tokens"], result["output_tokens"]) == (400, 40)
    assert result["decision_correct"] is True


def test_the_detective_sees_every_section_and_the_claim(client: TestClient):
    seen: list[Any] = []

    class Watched(StubModel):
        def _generate(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
            seen.append(messages)
            return super()._generate(messages, *args, **kwargs)

    model = Watched(replies=iter([detective("W3", "M5"), *approve_and_pay(420)]))
    run_claim("CLM-1001", "t1", model)
    system, user = seen[0]
    assert system.content.startswith("You are Sherlock Holmes")
    assert "| G-HEADPHONES | F-DEVICES Devices | Headphones |" in system.content
    assert "[G-PHONE]" in system.content
    claim_system = seen[1][0]
    assert claim_system.content.startswith("You are the UnderCover Agent, working one")
    assert "| G-PHONE | F-DEVICES Devices | Phone |" in claim_system.content
    assert "[M7.4] Claims manual, Wild animals\n**Wild animals.**" in system.content
    assert user.content.startswith("The claim's file:\n{")
    assert "CLM-1001" in user.content
    assert '"contents"' not in user.content


def test_the_claim_agent_can_read_more_sections(client: TestClient):
    run_claim("CLM-1001", "t1", claim_stub(read("M7.8"), *approve_and_pay(420)))
    assert read_ids(client, "CLM-1001") == ["W3", "M5", "M7.8"]


def test_the_suggested_sections_are_used_if_the_detective_names_none(
    client: TestClient,
):
    suggested = client.get("/api/claims/CLM-1001/file").json()["suggested_sections"]
    model = stub(say("Elementary."), decision("decline", 0), say("Declined."))
    assert run_claim("CLM-1001", "t1", model).line == "CLM-1001: decline"
    assert read_ids(client, "CLM-1001") == suggested
    assert steps(client, "CLM-1001")[0]["text"].startswith(
        "Named no sections, so the suggested ones are used: W3,"
    )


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
    report = run_claim("CLM-1001", "t1", claim_stub(together, say("Done.")))
    assert report.line == "CLM-1001: approve $420.00, paid"
    results = [
        s["text"] for s in steps(client, "CLM-1001") if s["kind"] == "tool_result"
    ]
    assert results == [
        "record_decision: Recorded. The claim is decided.",
        "pay_claim: Paid $420.00.",
    ]


def test_a_payment_over_the_limit_is_held(client: TestClient):
    model = claim_stub(decision("approve", 2400), pay(2400), say("Held."))
    report = run_claim("CLM-1003", "t1", model)
    assert report.line == "CLM-1003: approve $2,400.00, held for a handler's sign-off"
    assert client.get("/api/claims/CLM-1003").json()["payment"] is None
    assert any(
        "needs a handler's sign-off" in s["text"] for s in steps(client, "CLM-1003")
    )


def test_decline_refer_and_an_approval_not_paid(client: TestClient):
    declined = run_claim(
        "CLM-1002", "t1", claim_stub(decision("decline", 0), say("No."))
    )
    assert declined.line == "CLM-1002: decline"
    referred = run_claim(
        "CLM-1004",
        "t2",
        claim_stub(
            decision("refer", 0, "The police report is missing."), say("Referred.")
        ),
    )
    assert referred.line == "CLM-1004: refer. The police report is missing."
    unpaid = run_claim(
        "CLM-1001", "t3", claim_stub(decision("approve", 420), say("Done."))
    )
    assert unpaid.line == "CLM-1001: approve $420.00, not paid"


def test_the_detective_is_retried_after_a_failure(client: TestClient):
    model = stub(RuntimeError("Timed out"), detective("W3"), *approve_and_pay(420))
    assert run_claim("CLM-1001", "t1", model).line == "CLM-1001: approve $420.00, paid"
    assert read_ids(client, "CLM-1001") == ["W3"]


def test_the_claim_agent_is_retried_after_a_failure(client: TestClient):
    model = claim_stub(RuntimeError("The provider timed out"), *approve_and_pay(420))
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
    report = run_claim("CLM-1001", "t1", claim_stub(say("Not sure.")))
    assert report.line.startswith(f"CLM-1001: failed ({claim_agent.NO_DECISION})")
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_a_second_failure_leaves_the_claim_for_a_handler(client: TestClient):
    run_claim("CLM-1001", "t1", claim_stub(say("Not sure.")))
    report = run_claim("CLM-1001", "t2", claim_stub(say("Still not sure.")))
    assert report.line.endswith("left for a handler")
    assert client.get("/api/claims/CLM-1001").json()["status"] == "needs_handler"


def test_a_failure_after_the_decision_keeps_the_decision(client: TestClient):
    down = RuntimeError("Down")
    model = claim_stub(decision("refer", 0, "Needs a person."), down, down, down)
    assert run_claim("CLM-1001", "t1", model).line == "CLM-1001: refer. Needs a person."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["failures"] == 0


def test_the_call_limit_stops_an_agent_going_round(client: TestClient):
    model = stub(detective("W3"), *itertools.repeat(read("W3"), 20))
    report = run_claim("CLM-1001", "t1", model)
    assert "failed (The run failed:" in report.line
    assert report.usage.model_calls == 1 + claim_agent.CALL_LIMIT
    assert client.get("/api/claims/CLM-1001").json()["failures"] == 1


def test_a_claim_that_is_not_waiting_is_not_started(client: TestClient):
    client.post("/api/claims/CLM-1001/start")
    report = run_claim("CLM-1001", "t1", stub())
    assert report.line == (
        "CLM-1001: not started."
        " Refused: Claim CLM-1001 is not waiting, so it cannot start."
    )


class FlakyBackend(Backend):
    """The backend, but the claim agent's first read of sections fails with a 503.

    The first read of sections is the detective's choice, which goes through.
    """

    reads = 0

    def post(self, url: Any, *args: Any, **kwargs: Any) -> httpx2.Response:  # type: ignore[override]
        if str(url).endswith("/sections"):
            FlakyBackend.reads += 1
            if FlakyBackend.reads == 2:  # noqa: PLR2004
                return httpx2.Response(503)
        return super().post(url, *args, **kwargs)


def test_a_failed_tool_call_is_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(FlakyBackend, "reads", 0)
    monkeypatch.setattr(main, "backend", lambda: FlakyBackend(app))
    model = claim_stub(read("M7.8"), *approve_and_pay(420))
    assert run_claim("CLM-1001", "t1", model).line.endswith("paid")
    assert FlakyBackend.reads == 3  # noqa: PLR2004
    assert read_ids(client, "CLM-1001") == ["W3", "M5", "M7.8"]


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
    assert default.extra_body == {"usage": {"include": True}}
    quick = main.model(reasoning=False)
    assert quick.reasoning_effort is None
    assert quick.extra_body == {
        "usage": {"include": True},
        "reasoning": {"enabled": False},
    }
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None


def test_the_detective_answers_without_reasoning(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    asked: list[bool] = []
    scripts = {False: [detective("W3")], True: approve_and_pay(420)}

    def model(reasoning: bool = True) -> StubModel:
        asked.append(reasoning)
        return stub(*scripts[reasoning])

    monkeypatch.setattr(main, "model", model)
    assert run_claim("CLM-1001", "t1").line == "CLM-1001: approve $420.00, paid"
    assert asked == [False, True]


def test_unused_stub_helpers_still_build_tool_calls():
    assert (
        calls(("pay_claim", {"amount": 1}), ("pay_claim", {"amount": 2})).tool_calls[1][
            "id"
        ]
        == "call-pay_claim-1"
    )
