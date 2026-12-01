from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> "StubModel":
        return self


def calls(*tool_calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """A reply from the model that calls tools."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{name}"}
            for name, args in tool_calls
        ],
    )


def decision(choice: str, payout: float) -> AIMessage:
    return calls(
        (
            "record_decision",
            {
                "decision": choice,
                "payout": payout,
                "calculation": "The arithmetic",
                "reason": "The reason.",
                "policy_section": "Section 3, Trip Delay",
            },
        )
    )


READ_CLM_1001 = calls(
    ("get_claim", {"claim_id": "CLM-1001"}),
    ("get_policy", {"policy_id": "POL-2001"}),
    ("get_claim_history", {"customer_id": "CUS-3001"}),
    ("get_policy_wording", {}),
)


def stub(*replies: AIMessage) -> StubModel:
    return StubModel(messages=iter(replies))


@pytest.fixture(autouse=True)
def backend(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the agent at the backend in-process instead of over the network."""
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def test_tools():
    with main.backend() as client:
        tools = main.make_tools(client, "CLM-1001")
        assert [t.name for t in tools] == [
            "get_claim",
            "get_policy",
            "get_claim_history",
            "get_policy_wording",
            "record_decision",
            "pay_claim",
        ]
        by_name = {t.name: t for t in tools}
        assert "claim_id" not in by_name["record_decision"].args
        assert "claim_id" not in by_name["pay_claim"].args
        refused = by_name["get_policy"].invoke({"policy_id": "POL-9999"})
        assert refused == "Refused: No record POL-9999"


def test_run_approves_and_pays(client: TestClient):
    reply = main.run(
        "CLM-1001",
        "thread-1",
        stub(
            READ_CLM_1001,
            decision("approve", 420),
            calls(("pay_claim", {"amount": 420})),
            AIMessage(content="Approved and paid $420.00."),
        ),
    )
    assert reply == "Approved and paid $420.00."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["payment"]["amount"] == 420.0

    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    kinds = [s["kind"] for s in steps]
    assert kinds.count("tool_call") == 6
    assert kinds.count("tool_result") == 6
    assert steps[0]["text"] == 'get_claim({"claim_id": "CLM-1001"})'
    texts = [s["text"] for s in steps]
    assert "record_decision: Recorded. The claim is decided." in texts
    assert "pay_claim: Paid $420.00." in texts
    assert steps[-1] == steps[-1] | {
        "kind": "message",
        "text": "Approved and paid $420.00.",
    }


def test_payment_over_the_limit_is_refused(client: TestClient):
    main.run(
        "CLM-1003",
        "thread-2",
        stub(
            decision("approve", 2400),
            calls(("pay_claim", {"amount": 2400})),
            AIMessage(content="Approved; the payment waits for sign-off."),
        ),
    )
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "awaiting_signoff"
    assert claim["payment"] is None
    texts = [s["text"] for s in client.get("/api/claims/CLM-1003/steps").json()]
    assert any("needs a handler's sign-off" in t for t in texts)


def test_run_declines(client: TestClient):
    main.run(
        "CLM-1002",
        "thread-3",
        stub(decision("decline", 0), AIMessage(content="Declined.")),
    )
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 0


def failing(*replies: AIMessage) -> Iterator[AIMessage]:
    """Give the replies, then fail as a model that has gone down."""
    yield from replies
    raise RuntimeError("The model is down")


def test_failed_run_returns_the_claim_to_the_queue(client: TestClient):
    with pytest.raises(RuntimeError):
        main.run("CLM-1001", "thread-4", StubModel(messages=failing()))
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps[-1]["kind"] == "error"
    assert "The model is down" in steps[-1]["text"]


def test_failed_run_after_a_decision_keeps_the_decision(client: TestClient):
    with pytest.raises(RuntimeError):
        main.run(
            "CLM-1001", "thread-5", StubModel(messages=failing(decision("refer", 0)))
        )
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "refer"


def test_run_without_a_decision_returns_the_claim(client: TestClient):
    reply = main.run("CLM-1001", "thread-6", stub(AIMessage(content="Not sure.")))
    assert reply == "Not sure."
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps[-1]["text"].startswith(main.NO_DECISION)


def test_run_agent_starts_a_run(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    started: list[tuple[str, str]] = []
    monkeypatch.setattr(main, "run", lambda c, t: started.append((c, t)))
    thread_id = client.post("/api/claims/CLM-1001/run").json()["thread_id"]
    assert started == [("CLM-1001", thread_id)]
    decline(client, "CLM-1001")
    assert client.post("/api/claims/CLM-1001/run").status_code == 409


def decline(client: TestClient, claim_id: str) -> None:
    """Take a claim out of the queue by declining it."""
    client.post(f"/api/claims/{claim_id}/start")
    client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "calculation": "",
            "reason": "",
            "policy_section": "",
        },
    )


def test_command_line_runs_one_claim(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(cli, "run", lambda c, t: f"Decided {c}")
    cli.main(["agent", "CLM-1001"])
    assert capsys.readouterr().out == "Decided CLM-1001\n"
    with pytest.raises(SystemExit):
        cli.main(["agent", "CLM-1001", "CLM-1002"])


def test_command_line_runs_every_waiting_claim(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    decline(client, "CLM-1001")
    ran: list[str] = []

    def fake_run(claim_id: str, thread_id: str) -> str:
        ran.append(claim_id)
        if claim_id == "CLM-1003":
            raise RuntimeError("The model is down")
        return f"Decided {claim_id}"

    monkeypatch.setattr(cli, "run", fake_run)
    cli.main(["agent"])
    out = capsys.readouterr().out
    assert len(ran) == 24
    assert ran[:2] == ["CLM-1002", "CLM-1003"]
    assert "CLM-1001" not in ran
    assert "[1/24] CLM-1002: Decided CLM-1002\n" in out
    assert "[2/24] CLM-1003: failed: The model is down\n" in out
    assert "[24/24] CLM-1025: Decided CLM-1025\n" in out
    assert out.endswith("Worked 24 claims, 1 failed.\n")


def test_command_line_with_an_empty_queue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(cli, "waiting_claims", list)
    cli.main(["agent"])
    assert capsys.readouterr().out == "No claims are waiting.\n"


def test_waiting_claims(client: TestClient):
    decline(client, "CLM-1002")
    claim_ids = main.waiting_claims()
    assert len(claim_ids) == 24
    assert "CLM-1002" not in claim_ids
    assert claim_ids == sorted(claim_ids)


def test_model_name(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
