from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent import main, tools
from backend.main import app


class StubModel(BaseChatModel):
    """A chat model that gives scripted replies, or raises scripted errors."""

    replies: list[Any]
    prompts: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "stub"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.prompts.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def call(name, call_id, **args):
    return {"name": name, "args": args, "id": call_id}


def script(*replies):
    return StubModel(replies=list(replies))


@pytest.fixture(autouse=True)
def backend(client, monkeypatch):
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)
    return client


def read_everything(claim_id, policy_id, customer_id):
    return AIMessage(
        content="",
        tool_calls=[
            call("get_claim", "1", claim_id=claim_id),
            call("get_policy", "2", policy_id=policy_id),
            call("get_claim_history", "3", customer_id=customer_id),
            call("get_contents", "4", document="claims_manual"),
        ],
    )


def read_sections(claim_id):
    return AIMessage(
        content="",
        tool_calls=[
            call(
                "read_section",
                "7",
                claim_id=claim_id,
                document="policy_wording",
                section=3,
            ),
            call(
                "read_section",
                "8",
                claim_id=claim_id,
                document="claims_manual",
                section=10,
            ),
        ],
    )


def decide(claim_id, payout):
    return AIMessage(
        content="",
        tool_calls=[
            call(
                "decide_claim",
                "5",
                claim_id=claim_id,
                decision="approve",
                payout=payout,
                reason="The delay is covered.",
                policy_section="Section 3, Trip Delay",
            )
        ],
    )


def pay(claim_id, amount):
    return AIMessage(
        content="",
        tool_calls=[call("pay_claim", "6", claim_id=claim_id, amount=amount)],
    )


def test_work_reads_decides_pays_and_records_each_step(backend):
    stub = script(
        read_everything("CLM-1001", "POL-2001", "CUS-3001"),
        read_sections("CLM-1001"),
        decide("CLM-1001", 420.0),
        pay("CLM-1001", 420.0),
        AIMessage(content="Approved, $420.00 paid."),
    )
    assert main.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"

    claim = backend.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    # Both sections are read in parallel, so they're recorded in either order.
    assert {(r["document"], r["section"]) for r in claim["reads"]} == {
        ("policy_wording", 3),
        ("claims_manual", 10),
    }

    steps = backend.get("/api/claims/CLM-1001/steps").json()
    kinds = [step["kind"] for step in steps]
    assert kinds == ["tool_call"] * 4 + ["tool_result"] * 4 + [
        "tool_call",
        "tool_call",
        "tool_result",
        "tool_result",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "message",
    ]
    texts = [step["text"] for step in steps]
    assert texts[0] == 'get_claim(claim_id="CLM-1001")'
    assert texts[3] == 'get_contents(document="claims_manual")'
    results = sorted(texts[4:8])
    assert results[0].startswith('get_claim: {"claim_id":"CLM-1001"')
    assert results[1].startswith('get_claim_history: {"customer_id":"CUS-3001"')
    assert results[2].startswith('get_contents: {"document":"claims_manual"')
    assert results[3].startswith('get_policy: {"policy_id":"POL-2001"')
    assert texts[8] == (
        'read_section(claim_id="CLM-1001", document="policy_wording", section=3)'
    )
    assert any('"title":"Meals without receipts"' in text for text in texts[10:12])
    assert texts[12].startswith('decide_claim(claim_id="CLM-1001", decision="approve"')
    assert texts[-1] == "Approved, $420.00 paid."


def test_payment_over_the_limit_is_refused_to_the_agent(backend):
    stub = script(
        read_everything("CLM-1002", "POL-2002", "CUS-3002"),
        decide("CLM-1002", 1150.0),
        pay("CLM-1002", 1150.0),
        AIMessage(content="Approved, waiting for sign-off."),
    )
    assert main.work("CLM-1002", stub) == (
        "CLM-1002  approve  $1,150.00  waiting_for_sign_off"
    )

    claim = backend.get("/api/claims/CLM-1002").json()
    assert claim["payment"] is None
    steps = backend.get("/api/claims/CLM-1002/steps").json()
    refusal = "A payout over $1,000.00 needs a handler's sign-off."
    assert (steps[-2]["kind"], steps[-2]["text"]) == (
        "tool_result",
        f'pay_claim: {{"detail":"{refusal}"}}',
    )


def test_the_agent_follows_the_instructions_from_the_api(backend):
    stub = script(AIMessage(content="Referred."))
    main.work("CLM-1001", stub)
    system = stub.prompts[0][0]
    assert system.type == "system"
    assert system.text == backend.get("/api/instructions").json()["text"]


def test_work_needs_a_waiting_claim(backend):
    backend.post("/api/claims/CLM-1001/start")
    stub = script(AIMessage(content="Hello"))
    assert main.work("CLM-1001", stub) == (
        "CLM-1001  not started: CLM-1001 is in progress, not waiting"
    )
    assert stub.prompts == []
    assert backend.get("/api/claims/CLM-1001/steps").json() == []


def failing():
    """A model whose every call fails, retries included."""
    return script(*[RuntimeError("Provider returned error")] * 4)


def test_a_failed_claim_goes_back_in_the_queue(backend):
    assert main.work("CLM-1003", failing()) == (
        "CLM-1003  failed: RuntimeError: Provider returned error  waiting"
    )
    claim = backend.get("/api/claims/CLM-1003").json()
    assert (claim["status"], claim["failures"], claim["decision"]) == (
        "waiting",
        1,
        None,
    )
    step = backend.get("/api/claims/CLM-1003/steps").json()[-1]
    assert (step["kind"], step["text"]) == (
        "error",
        "Attempt 1 failed: RuntimeError: Provider returned error. Back in the queue.",
    )


def test_a_claim_that_fails_twice_is_left_for_a_handler(backend):
    main.work("CLM-1003", failing())
    assert main.work("CLM-1003", failing()) == (
        "CLM-1003  failed: RuntimeError: Provider returned error  left_for_handler"
    )
    assert main.work("CLM-1003", failing()).startswith("CLM-1003  not started: ")
    errors = [
        step["text"]
        for step in backend.get("/api/claims/CLM-1003/steps").json()
        if step["kind"] == "error"
    ]
    assert len(errors) == 2
    assert errors[1].endswith("Left for a handler.")


def test_stopping_without_a_decision_is_a_failure(backend):
    assert main.work("CLM-1003", script(AIMessage(content="I'm not sure."))) == (
        "CLM-1003  failed: The agent finished without recording a decision.  waiting"
    )


def test_a_model_error_is_retried(backend):
    stub = script(
        RuntimeError("Provider returned error"),
        decide("CLM-1001", 420.0),
        AIMessage(content="Approved."),
    )
    assert main.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"
    assert backend.get("/api/claims/CLM-1001").json()["failures"] == 0


def test_a_tool_that_cannot_reach_the_backend_is_retried(backend, monkeypatch):
    real = tools.api
    refused = []

    def api(method, path, body=None):
        if not refused:
            refused.append(path)
            raise httpx.ConnectError("Connection refused")
        return real(method, path, body)

    monkeypatch.setattr(tools, "api", api)
    stub = script(
        AIMessage(content="", tool_calls=[call("get_claim", "1", claim_id="CLM-1001")]),
        decide("CLM-1001", 420.0),
        AIMessage(content="Approved."),
    )
    assert main.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"
    assert refused == ["/api/claims/CLM-1001"]
    texts = [s["text"] for s in backend.get("/api/claims/CLM-1001/steps").json()]
    assert texts[1].startswith('get_claim: {"claim_id":"CLM-1001"')


def test_an_agent_going_round_in_circles_is_stopped(backend, monkeypatch):
    monkeypatch.setattr(main, "CLAIM_STEP_LIMIT", 6)
    stub = script(
        *[
            AIMessage(
                content="", tool_calls=[call("get_claim", str(n), claim_id="CLM-1001")]
            )
            for n in range(10)
        ]
    )
    line = main.work("CLM-1001", stub)
    assert line.startswith("CLM-1001  failed: GraphRecursionError: Recursion limit")
    assert line.endswith("  waiting")


def test_a_claim_that_fails_after_its_decision_keeps_it(backend):
    stub = script(decide("CLM-1001", 420.0), *[RuntimeError("Provider down")] * 4)
    assert main.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"
    claim = backend.get("/api/claims/CLM-1001").json()
    assert claim["failures"] == 0
    kinds = [s["kind"] for s in backend.get("/api/claims/CLM-1001/steps").json()]
    assert "error" not in kinds


def test_the_agent_has_only_its_seven_tools():
    assert [tool.name for tool in tools.TOOLS] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "get_contents",
        "read_section",
        "decide_claim",
        "pay_claim",
    ]


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "deepseek/deepseek-v4.1-flash"
    assert main.model().reasoning_effort == "low"
    assert main.model().request_timeout == 120
    assert main.model().max_retries == 10
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None


def test_steps_keep_the_text_as_written():
    message = AIMessage(
        content="", tool_calls=[call("decide_claim", "1", reason="The plan’s limit")]
    )
    assert main.steps(message) == [
        ("tool_call", 'decide_claim(reason="The plan’s limit")')
    ]
