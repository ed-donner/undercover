import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

import agent.__main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture(autouse=True)
def test_backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def call(name, call_id, **args):
    return {"name": name, "args": args, "id": call_id}


def script(claim_id, decision, payout, *, pay):
    """The replies of a model that reads everything, decides and maybe pays."""
    claim = json.loads(main.get_claim.invoke({"claim_id": claim_id}))
    replies = [
        AIMessage(content="", tool_calls=[call("get_claim", "1", claim_id=claim_id)]),
        AIMessage(
            content="Reading the policy, the history and the wording.",
            tool_calls=[
                call("get_policy", "2", policy_id=claim["policy_id"]),
                call("get_claim_history", "3", customer_id=claim["customer_id"]),
                call("get_policy_wording", "4"),
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                call(
                    "decide_claim",
                    "5",
                    claim_id=claim_id,
                    decision=decision,
                    payout=payout,
                    reason="The reason.",
                    policy_section="3. Trip Delay",
                )
            ],
        ),
    ]
    if pay:
        replies.append(
            AIMessage(
                content="",
                tool_calls=[call("pay_claim", "6", claim_id=claim_id, amount=payout)],
            )
        )
    replies.append(AIMessage(content=f"{claim_id}: {decision}."))
    return StubModel(messages=iter(replies))


def claim(claim_id):
    return main.get(f"/api/claims/{claim_id}")


def test_approve_and_pay():
    reply = main.run(
        "CLM-1001", "thread-1", script("CLM-1001", "approve", 420.0, pay=True)
    )
    assert reply == "CLM-1001: approve."
    result = claim("CLM-1001")
    assert result["status"] == "decided"
    assert result["decision"]["payout"] == 420.0
    assert result["payment"]["amount"] == 420.0


def test_payment_over_the_limit_waits_for_sign_off():
    main.run("CLM-1001", "thread-1", script("CLM-1001", "approve", 1250.0, pay=True))
    result = claim("CLM-1001")
    assert result["status"] == "awaiting_sign_off"
    assert result["payment"] is None
    results = [
        s["content"]
        for s in main.get("/api/claims/CLM-1001/steps")
        if s["kind"] == "tool_result" and s["name"] == "pay_claim"
    ]
    assert results == [
        "Refused: A payout over $1,000.00 needs a handler's sign-off. "
        "The payment waits until a handler signs off."
    ]


def test_decline():
    main.run("CLM-1002", "thread-2", script("CLM-1002", "decline", 0, pay=False))
    result = claim("CLM-1002")
    assert result["status"] == "decided"
    assert result["decision"]["reason"] == "The reason."
    assert result["decision"]["policy_section"] == "3. Trip Delay"


def test_every_step_is_logged():
    main.run("CLM-1001", "thread-1", script("CLM-1001", "approve", 420.0, pay=True))
    steps = main.get("/api/claims/CLM-1001/steps")
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    logged = [(s["kind"], s["name"]) for s in steps]
    assert logged[:7] == [
        ("start", "start_claim"),
        ("tool_call", "get_claim"),
        ("tool_result", "get_claim"),
        ("reply", "agent"),
        ("tool_call", "get_policy"),
        ("tool_call", "get_claim_history"),
        ("tool_call", "get_policy_wording"),
    ]
    assert set(logged[7:10]) == {
        ("tool_result", "get_policy"),
        ("tool_result", "get_claim_history"),
        ("tool_result", "get_policy_wording"),
    }
    assert logged[10:] == [
        ("tool_call", "decide_claim"),
        ("tool_result", "decide_claim"),
        ("tool_call", "pay_claim"),
        ("tool_result", "pay_claim"),
        ("reply", "agent"),
    ]
    assert json.loads(steps[1]["content"]) == {"claim_id": "CLM-1001"}
    assert steps[-1]["content"] == "CLM-1001: approve."


def test_a_refused_decision_goes_back_to_the_model():
    main.run("CLM-1001", "thread-1", script("CLM-1001", "decline", 50.0, pay=False))
    result = [
        s["content"]
        for s in main.get("/api/claims/CLM-1001/steps")
        if s["name"] == "decide_claim" and s["kind"] == "tool_result"
    ][0]
    assert result.startswith("Refused:")
    assert claim("CLM-1001")["status"] == "in_progress"


def test_a_wrong_id_goes_back_to_the_model():
    replies = [
        AIMessage(
            content="",
            tool_calls=[call("get_claim_history", "1", customer_id="CLM-1001")],
        ),
        AIMessage(content="That id was wrong."),
    ]
    reply = main.run("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
    assert reply == "That id was wrong."
    results = [
        s["content"]
        for s in main.get("/api/claims/CLM-1001/steps")
        if s["kind"] == "tool_result"
    ]
    assert results == ['{"detail":"CLM-1001 not found"}']


def test_tools_cannot_sign_off():
    assert [t.name for t in main.TOOLS] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "get_policy_wording",
        "decide_claim",
        "pay_claim",
    ]


def test_tools_read_through_the_api():
    policy = json.loads(main.get_policy.invoke({"policy_id": "POL-2001"}))
    assert policy["plan_details"]["plan"] == "premium"
    history = json.loads(main.get_claim_history.invoke({"customer_id": "CUS-3001"}))
    assert "email" not in history
    assert main.get_policy_wording.invoke({}).startswith("# UnderCover")


def test_cli_works_waiting_claims_in_order(monkeypatch, capsys):
    worked = []

    def fake_run(claim_id, thread_id):
        worked.append(claim_id)
        main.run(claim_id, thread_id, script(claim_id, "refer", 0, pay=False))

    main.run("CLM-1002", "thread-0", script("CLM-1002", "decline", 0, pay=False))
    monkeypatch.setattr(cli, "run", fake_run)
    cli.main([])
    assert worked == ["CLM-1001"] + [f"CLM-{n}" for n in range(1003, 1026)]
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 24
    assert lines[0] == "CLM-1001  refer    $      0.00  decided"


def test_cli_works_one_claim(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "run",
        lambda claim_id, thread_id: main.run(
            claim_id, thread_id, script(claim_id, "approve", 1250.0, pay=True)
        ),
    )
    cli.main(["CLM-1005"])
    assert capsys.readouterr().out == (
        "CLM-1005  approve  $  1,250.00  waiting for a handler's sign-off\n"
    )


def test_cli_with_no_decision(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "run",
        lambda claim_id, thread_id: main.run(
            claim_id, thread_id, StubModel(messages=iter([AIMessage(content="Hmm.")]))
        ),
    )
    cli.main(["CLM-1003"])
    assert capsys.readouterr().out == "CLM-1003  no decision  in progress\n"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().max_retries == 10
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
