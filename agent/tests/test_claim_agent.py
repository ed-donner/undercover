import httpx
import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from agent import api, claims, tools
from agent.tests.stub import call, calls, script


def read_everything(policy_id, customer_id):
    return calls(
        call("get_claim", "1"),
        call("get_policy", "2", policy_id=policy_id),
        call("get_claim_history", "3", customer_id=customer_id),
        call("get_contents", "4", document="claims_manual"),
    )


def read_sections():
    return calls(
        call("read_section", "7", document="policy_wording", section=3),
        call("read_section", "8", document="claims_manual", section=10),
    )


def decide(payout):
    return calls(
        call(
            "decide_claim",
            "5",
            decision="approve",
            payout=payout,
            reason="The delay is covered.",
            policy_section="Section 3, Trip Delay",
        )
    )


def pay(amount):
    return calls(call("pay_claim", "6", amount=amount))


def test_work_reads_decides_pays_and_records_each_step(backend):
    stub = script(
        read_everything("POL-2001", "CUS-3001"),
        read_sections(),
        decide(420.0),
        pay(420.0),
        AIMessage(content="Approved, $420.00 paid."),
    )
    assert claims.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided  paid"

    claim = backend.get("/api/claims/CLM-1001").json()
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
    assert texts[0] == "get_claim()"
    assert texts[3] == 'get_contents(document="claims_manual")'
    results = sorted(texts[4:8])
    assert results[0].startswith('get_claim: {"claim_id": "CLM-1001"')
    assert results[1].startswith('get_claim_history: {"customer_id": "CUS-3001"')
    assert results[2].startswith('get_contents: {"document": "claims_manual"')
    assert results[3].startswith('get_policy: {"policy_id": "POL-2001"')
    assert texts[8] == 'read_section(document="policy_wording", section=3)'
    assert any('"title": "Meals without receipts"' in text for text in texts[10:12])
    assert texts[12].startswith('decide_claim(decision="approve"')
    assert texts[-1] == "Approved, $420.00 paid."


def test_payment_over_the_limit_is_refused_to_the_agent(backend):
    stub = script(
        read_everything("POL-2002", "CUS-3002"),
        decide(1150.0),
        pay(1150.0),
        AIMessage(content="Approved, waiting for sign-off."),
    )
    assert claims.work("CLM-1002", stub) == (
        "CLM-1002  approve  $1,150.00  waiting_for_sign_off"
    )

    claim = backend.get("/api/claims/CLM-1002").json()
    assert claim["payment"] is None
    refusal = stub.prompts[3][-1]
    assert isinstance(refusal, ToolMessage)
    assert (refusal.type, refusal.status, refusal.text) == (
        "tool",
        "error",
        "A payout over $1,000.00 needs a handler's sign-off.",
    )
    step = backend.get("/api/claims/CLM-1002/steps").json()[-2]
    assert (step["kind"], step["text"]) == (
        "tool_result",
        "pay_claim: A payout over $1,000.00 needs a handler's sign-off.",
    )


def test_the_tools_act_only_on_the_claim_being_worked(backend):
    stub = script(
        calls(call("read_section", "1", document="claims_manual", section=10)),
        AIMessage(content="Referred."),
    )
    claims.work("CLM-1004", stub)
    reads = backend.get("/api/claims/CLM-1004").json()["reads"]
    assert [(r["document"], r["section"]) for r in reads] == [("claims_manual", 10)]

    model_args = {
        tool.name: sorted(
            convert_to_openai_tool(tool)["function"]["parameters"]["properties"]
        )
        for tool in tools.CLAIM_TOOLS
    }
    assert model_args == {
        "get_claim": [],
        "get_policy": ["policy_id"],
        "get_claim_history": ["customer_id"],
        "get_contents": ["document"],
        "read_section": ["document", "section"],
        "decide_claim": ["decision", "payout", "policy_section", "reason"],
        "pay_claim": ["amount"],
    }


def test_the_agent_follows_the_instructions_from_the_api(backend):
    stub = script(AIMessage(content="Referred."))
    claims.work("CLM-1001", stub)
    system, request = stub.prompts[0][:2]
    assert system.type == "system"
    assert system.text == backend.get("/api/instructions").json()["claim"]
    assert request.text == "Work claim CLM-1001."


def test_work_needs_a_waiting_claim(backend):
    backend.post("/api/claims/CLM-1001/start")
    stub = script(AIMessage(content="Hello"))
    with pytest.raises(api.ApiError, match="CLM-1001 is in progress, not waiting"):
        claims.work("CLM-1001", stub)
    assert stub.prompts == []
    assert backend.get("/api/claims/CLM-1001/steps").json() == []


def failing():
    """A model whose every call fails, retries included."""
    return script(*[RuntimeError("Provider returned error")] * 4)


def test_a_failed_claim_goes_back_in_the_queue(backend):
    assert claims.work("CLM-1003", failing()) == (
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
    claims.work("CLM-1003", failing())
    assert claims.work("CLM-1003", failing()) == (
        "CLM-1003  failed: RuntimeError: Provider returned error  left_for_handler"
    )
    with pytest.raises(api.ApiError, match="is left for handler, not waiting"):
        claims.work("CLM-1003", failing())
    errors = [
        step["text"]
        for step in backend.get("/api/claims/CLM-1003/steps").json()
        if step["kind"] == "error"
    ]
    assert len(errors) == 2
    assert errors[1].endswith("Left for a handler.")


def test_stopping_without_a_decision_is_a_failure(backend):
    assert claims.work("CLM-1003", script(AIMessage(content="I'm not sure."))) == (
        "CLM-1003  failed: The agent finished without recording a decision.  waiting"
    )


def test_a_model_error_is_retried(backend):
    stub = script(
        RuntimeError("Provider returned error"),
        decide(420.0),
        AIMessage(content="Approved."),
    )
    assert claims.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"
    assert backend.get("/api/claims/CLM-1001").json()["failures"] == 0


def test_a_tool_that_cannot_reach_the_backend_is_retried(backend, monkeypatch):
    real = api.call
    refused = []

    def flaky(method, path, body=None):
        if (method, path) == ("GET", "/claims/CLM-1001") and not refused:
            refused.append(path)
            raise httpx.ConnectError("Connection refused")
        return real(method, path, body)

    monkeypatch.setattr(api, "call", flaky)
    stub = script(
        calls(call("get_claim", "1")), decide(420.0), AIMessage(content="Approved.")
    )
    assert claims.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"
    assert refused == ["/claims/CLM-1001"]
    texts = [s["text"] for s in backend.get("/api/claims/CLM-1001/steps").json()]
    assert texts[1].startswith('get_claim: {"claim_id": "CLM-1001"')


def test_an_agent_going_round_in_circles_is_stopped(backend, monkeypatch):
    monkeypatch.setattr(claims, "CLAIM_STEP_LIMIT", 6)
    stub = script(*[calls(call("get_claim", str(n))) for n in range(10)])
    line = claims.work("CLM-1001", stub)
    assert line.startswith("CLM-1001  failed: GraphRecursionError: Recursion limit")
    assert line.endswith("  waiting")


def test_a_claim_that_fails_after_its_decision_keeps_it(backend):
    stub = script(decide(420.0), *[RuntimeError("Provider down")] * 4)
    assert claims.work("CLM-1001", stub) == "CLM-1001  approve  $420.00  decided"
    claim = backend.get("/api/claims/CLM-1001").json()
    assert claim["failures"] == 0
    kinds = [s["kind"] for s in backend.get("/api/claims/CLM-1001/steps").json()]
    assert "error" not in kinds


def test_steps_keep_the_text_as_written():
    message = calls(call("decide_claim", "1", reason="The plan’s limit"))
    assert claims.steps(message) == [
        ("tool_call", 'decide_claim(reason="The plan’s limit")')
    ]
