import json

import pytest
from langchain_core.messages import AIMessage

from agent import main, tools
from agent.tests.stubs import StubModel, calls, stub
from backend.main import INSTRUCTIONS


def decision(claim_id, verdict, payout):
    return {
        "claim_id": claim_id,
        "decision": verdict,
        "payout": payout,
        "reason": "The delay was covered. The costs come to the amount paid.",
        "policy_section": "Section 3, Trip Delay",
    }


def test_works_a_claim_through_the_tools(client):
    model = stub(
        AIMessage(
            content="Reading the claim.",
            tool_calls=[
                {"name": "get_claim", "args": {"claim_id": "CLM-1001"}, "id": "1"}
            ],
        ),
        calls(
            ("get_policy", {"policy_id": "POL-2001"}),
            ("get_claim_history", {"customer_id": "CUS-3001"}),
            ("get_policy_wording", {}),
        ),
        calls(("record_decision", decision("CLM-1001", "approve", 420.0))),
        calls(("pay_claim", {"claim_id": "CLM-1001", "amount": 420.0})),
        AIMessage(content="Approved and paid $420.00."),
    )
    assert main.run("CLM-1001", "thread-1", model) == "Approved and paid $420.00."

    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"] == "approve"
    assert claim["paid_amount"] == 420.0

    steps = client.get("/api/claims/CLM-1001/steps").json()
    kinds = [(s["kind"], s["title"]) for s in steps]
    assert kinds[:6] == [
        ("message", "Agent"),
        ("tool_call", "get_claim"),
        ("tool_result", "get_claim"),
        ("tool_call", "get_policy"),
        ("tool_call", "get_claim_history"),
        ("tool_call", "get_policy_wording"),
    ]
    # Tools called together run in parallel, so their results arrive in any order.
    assert set(kinds[6:9]) == {
        ("tool_result", "get_policy"),
        ("tool_result", "get_claim_history"),
        ("tool_result", "get_policy_wording"),
    }
    assert kinds[9:] == [
        ("tool_call", "record_decision"),
        ("tool_result", "record_decision"),
        ("tool_call", "pay_claim"),
        ("tool_result", "pay_claim"),
        ("message", "Agent"),
    ]
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert json.loads(steps[1]["detail"]) == {"claim_id": "CLM-1001"}
    results = [s for s in steps if s["kind"] == "tool_result"]
    wording = next(s for s in results if s["title"] == "get_policy_wording")
    assert wording["detail"].startswith("# UnderCover Travel Insurance")


def test_the_backend_blocks_a_payment_the_agent_tries_over_the_limit(client):
    model = stub(
        calls(("record_decision", decision("CLM-1002", "approve", 1500.0))),
        calls(("pay_claim", {"claim_id": "CLM-1002", "amount": 1500.0})),
        AIMessage(content="Approved; the payment waits for a handler."),
    )
    main.run("CLM-1002", "thread-1", model)

    steps = client.get("/api/claims/CLM-1002/steps").json()
    assert steps[-2]["title"] == "pay_claim"
    assert steps[-2]["detail"] == (
        "Refused (403): A payout over $1,000.00 needs a handler's sign-off "
        "before it can be paid"
    )
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["paid_amount"] is None


def test_a_failed_run_records_an_error_and_can_run_again(client):
    def replies():
        yield calls(("get_claim", {"claim_id": "CLM-1001"}))
        raise RuntimeError("The model provider is down")

    with pytest.raises(RuntimeError, match="The model provider is down"):
        main.run("CLM-1001", "thread-1", StubModel(messages=replies()))

    last = client.get("/api/claims/CLM-1001/steps").json()[-1]
    assert (last["kind"], last["title"]) == ("error", "The run failed")
    assert last["detail"] == "The model provider is down"
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"

    main.run(
        "CLM-1001",
        "thread-2",
        stub(
            calls(("record_decision", decision("CLM-1001", "refer", 0))),
            AIMessage(content="Referred."),
        ),
    )
    assert client.get("/api/claims/CLM-1001").json()["status"] == "decided"


def test_a_decided_claim_is_not_run_again(client):
    main.run(
        "CLM-1001",
        "thread-1",
        stub(
            calls(("record_decision", decision("CLM-1001", "decline", 0))),
            AIMessage(content="Declined."),
        ),
    )
    with pytest.raises(RuntimeError, match="409"):
        main.run("CLM-1001", "thread-2", stub(AIMessage(content="Again.")))


def test_the_system_prompt_is_the_backend_instructions(client, monkeypatch):
    prompts = []
    real = main.create_agent

    def spy(model, tools, system_prompt):
        prompts.append(system_prompt)
        return real(model, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(main, "create_agent", spy)
    main.run("CLM-1001", "thread-1", stub(AIMessage(content="Done.")))
    served = client.get("/api/instructions").json()["instructions"]
    assert prompts == [served]
    assert served == INSTRUCTIONS.read_text(encoding="utf-8")


def test_a_refused_tool_call_comes_back_as_text(client):
    assert (
        tools.get_claim.invoke({"claim_id": "CLM-9999"})
        == "Refused (404): No claim CLM-9999"
    )


def test_the_agent_has_the_six_tools():
    assert [t.name for t in tools.TOOLS] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "get_policy_wording",
        "record_decision",
        "pay_claim",
    ]


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_the_model_waits_out_rate_limits(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert main.model().max_retries == 10


def test_the_model_caps_its_replies_so_a_low_balance_still_works(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert main.model().max_tokens == 4096
