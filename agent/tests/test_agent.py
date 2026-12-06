import runpy

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from agent import __main__ as cli
from agent import main, tools
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(tools, "backend", lambda: TestClient(app))


def calls(*tool_calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"{name}-{index}"}
            for index, (name, args) in enumerate(tool_calls)
        ],
    )


CLM_1001 = ("CLM-1001", "POL-2001", "CUS-3001")
CLM_1003 = ("CLM-1003", "POL-2003", "CUS-3003")


def script(claim, decision, payout, final):
    claim_id, policy_id, customer_id = claim
    replies = [
        calls(("get_claim", {"claim_id": claim_id})),
        calls(
            ("get_policy", {"policy_id": policy_id}),
            ("get_claim_history", {"customer_id": customer_id}),
            ("get_policy_wording", {}),
        ),
        calls(
            (
                "record_decision",
                {
                    "claim_id": claim_id,
                    "decision": decision,
                    "payout": payout,
                    "reason": "The reason.",
                    "policy_section": "Section 3. Trip Delay",
                },
            )
        ),
    ]
    if decision == "approve":
        replies.append(calls(("pay_claim", {"claim_id": claim_id, "amount": payout})))
    replies.append(AIMessage(content=final))
    return StubModel(messages=iter(replies))


def get(path):
    return TestClient(app).get(path).json()


def step_texts(claim_id):
    return [(s["kind"], s["text"]) for s in get(f"/api/claims/{claim_id}/steps")]


def test_approve_under_the_limit_is_paid():
    llm = script(CLM_1001, "approve", 420, "Approved.")
    assert main.run("CLM-1001", "thread-1", llm) == "Approved."
    claim = get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420
    assert step_texts("CLM-1001") == [
        ("action", "Reading claim CLM-1001"),
        ("action", "Reading policy POL-2001"),
        ("action", "Reading the customer's claim history"),
        ("action", "Reading the policy wording"),
        ("action", "Recording the decision: approve, $420.00"),
        ("action", "Paying $420.00"),
        ("reply", "Approved."),
    ]


def test_approve_over_the_limit_waits_for_sign_off():
    llm = script(CLM_1003, "approve", 3800, "Waiting.")
    main.run("CLM-1003", "thread-1", llm)
    claim = get("/api/claims/CLM-1003")
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None
    steps = step_texts("CLM-1003")
    assert steps[-3] == ("action", "Paying $3,800.00")
    assert steps[-2][0] == "result"
    assert "needs a handler's sign-off" in steps[-2][1]


def test_decline_is_decided_unpaid():
    llm = script(CLM_1001, "decline", 0, "Declined.")
    main.run("CLM-1001", "thread-1", llm)
    claim = get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "decline"
    assert claim["payment"] is None


def test_agent_has_six_tools_and_instructions_from_the_backend(monkeypatch):
    seen = {}
    create_agent = main.create_agent

    def fake_create_agent(llm, tools, system_prompt):
        seen.update(tools=[t.name for t in tools], system_prompt=system_prompt)
        return create_agent(llm, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(main, "create_agent", fake_create_agent)
    main.run("CLM-1001", "thread-1", StubModel(messages=iter([AIMessage("Done.")])))
    assert seen["tools"] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "get_policy_wording",
        "record_decision",
        "pay_claim",
    ]
    assert seen["system_prompt"] == get("/api/instructions")["text"]


def test_run_refuses_a_decided_claim():
    llm = script(CLM_1001, "decline", 0, "Declined.")
    main.run("CLM-1001", "thread-1", llm)
    with pytest.raises(Exception, match="409 Conflict"):
        main.run("CLM-1001", "thread-2", llm)


def test_tool_refusal_reaches_the_model():
    text = tools.pay_claim.invoke({"claim_id": "CLM-1001", "amount": 10})
    assert text == '{"detail":"Claim CLM-1001 has no approval to pay."}'


def test_tool_reads_the_claim():
    assert '"claim_id":"CLM-1001"' in tools.get_claim.invoke({"claim_id": "CLM-1001"})


def test_server_error_raises(monkeypatch):
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    monkeypatch.setattr(
        tools, "backend", lambda: httpx.Client(base_url="http://x", transport=transport)
    )
    with pytest.raises(httpx.HTTPStatusError):
        tools.get_policy_wording.invoke({})


def test_tool_error_is_recorded():
    TestClient(app).post("/api/claims/CLM-1001/start", json={"thread_id": "t"})
    error = ToolMessage("Error: payout is missing", tool_call_id="1", status="error")
    main.record_message("CLM-1001", error)
    assert step_texts("CLM-1001") == [("result", "Error: payout is missing")]


@pytest.mark.parametrize(
    ("name", "args", "text"),
    [
        ("pay_claim", {"amount": 1250}, "Paying $1,250.00"),
        ("record_decision", {"decision": "refer"}, "Recording the decision: refer, "),
        ("pay_claim", {"amount": "lots"}, "Paying lots"),
        ("mystery", {}, "Calling mystery"),
    ],
)
def test_labels(name, args, text):
    assert main.label(name, args) == text


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def fake_run(claim_id, thread_id):
    client = TestClient(app)
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": thread_id})
    client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "refer",
            "payout": 0,
            "reason": "r",
            "policy_section": "s",
        },
    )
    worked.append(claim_id)


worked: list[str] = []


def test_cli_works_the_waiting_claims_in_order(monkeypatch, capsys):
    worked.clear()
    monkeypatch.setattr(cli, "run", fake_run)
    fake_run("CLM-1002", "earlier")
    cli.main([])
    assert worked[0] == "CLM-1002"
    assert worked[1:] == [f"CLM-{n}" for n in range(1001, 1026) if n != 1002]
    assert capsys.readouterr().out.splitlines()[0] == "CLM-1001  refer  $0.00  decided"


def test_cli_works_one_claim(monkeypatch, capsys):
    monkeypatch.setattr(main, "run", lambda claim_id, thread_id: "")
    monkeypatch.setattr("sys.argv", ["agent", "CLM-1001"])
    runpy.run_path("agent/__main__.py", run_name="__main__")
    assert capsys.readouterr().out == "CLM-1001  no decision  waiting\n"
