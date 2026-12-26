import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from agent.tools import make_tools
from backend.main import app

READ_TOOLS = ["get_claim", "get_policy", "get_claim_history", "get_policy_wording"]


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(name, args=None, call_id="1"):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args or {}, "id": call_id}]
    )


def decide(decision, payout):
    return call(
        "record_decision",
        {
            "decision": decision,
            "payout": payout,
            "reasons": "The reasons.",
            "policy_section": "3. Trip Delay",
        },
    )


def stub(*replies):
    return StubModel(messages=iter(replies))


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(cli, "backend", lambda: TestClient(app))
    return TestClient(app)


def test_run_reads_decides_and_pays(backend):
    reads = AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": {}, "id": str(i)}
            for i, name in enumerate(READ_TOOLS)
        ],
    )
    model = stub(
        reads,
        decide("approve", 420),
        call("pay_claim", {"amount": 420}),
        AIMessage(content="Approved and paid $420.00."),
    )
    assert main.run("CLM-1001", "thread-1", model) == "Approved and paid $420.00."
    claim = backend.get("/api/claims/CLM-1001").json()
    assert claim["state"] == "decided"
    assert claim["payment"]["amount"] == 420.0

    steps = backend.get("/api/claims/CLM-1001/steps").json()
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert [s["kind"] for s in steps] == [
        *["tool_call"] * 4,
        *["tool_result"] * 4,
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "message",
    ]
    assert [s["text"].split()[0] for s in steps[:4]] == READ_TOOLS
    assert steps[-2]["text"] == "pay_claim\nPaid $420.00. The claim is now decided."


def test_the_agent_cannot_pay_over_the_limit(backend):
    model = stub(
        decide("approve", 1250),
        call("pay_claim", {"amount": 1250}),
        AIMessage(content="Approved $1,250.00; waiting for sign-off."),
    )
    main.run("CLM-1008", "thread-1", model)
    claim = backend.get("/api/claims/CLM-1008").json()
    assert claim["state"] == "waiting_for_sign_off"
    assert claim["payment"] is None
    result = backend.get("/api/claims/CLM-1008/steps").json()[-2]
    assert result["kind"] == "tool_result"
    assert (
        "Refused: A payout over $1,000.00 needs a handler's sign-off" in result["text"]
    )


def test_claim_history_leaves_out_contact_details(backend):
    tools = {t.name: t for t in make_tools(backend, "CLM-1001")}
    history = tools["get_claim_history"].invoke({})
    assert "CLM-0412" in history
    for detail in ("maya.patel@example.com", "555 0143", "1988-03-14", "Wayne"):
        assert detail not in history


def test_tools_are_bound_to_one_claim(backend):
    tools = make_tools(backend, "CLM-1001")
    assert [t.name for t in tools] == [*READ_TOOLS, "record_decision", "pay_claim"]
    for t in tools:
        assert "claim_id" not in t.args
    assert "CLM-1001" in tools[0].invoke({})


def test_cli_works_waiting_claims_in_queue_order(backend, capsys):
    for n in range(1003, 1026):
        backend.post(f"/api/claims/CLM-{n}/start")
        backend.post(
            f"/api/claims/CLM-{n}/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reasons": "The reasons.",
                "policy_section": "9. General exclusions",
            },
        )
    model = stub(
        decide("refer", 0),
        AIMessage(content="Referred."),
        decide("approve", 1250),
        AIMessage(content="Approved."),
    )
    cli.main([], model)
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001: refer $0.00, the claim is decided",
        "CLM-1002: approve $1,250.00, the claim is waiting_for_sign_off",
    ]


def test_cli_works_one_claim_and_says_when_there_is_no_decision(capsys):
    cli.main(["CLM-1005"], stub(AIMessage(content="I need more time.")))
    assert capsys.readouterr().out == (
        "CLM-1005: no decision recorded, the claim is in_progress\n"
    )


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
