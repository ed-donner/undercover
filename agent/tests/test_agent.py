import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app

client = TestClient(app)


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": name}])


def script(claim_id, payout, final):
    return StubModel(
        messages=iter(
            [
                AIMessage(
                    content="Reading the claim.",
                    tool_calls=[
                        {"name": "get_claim", "args": {"claim_id": claim_id}, "id": "1"}
                    ],
                ),
                call("get_policy", policy_id="POL-2001"),
                call("get_customer_history", customer_id="CUS-3001"),
                call(
                    "record_decision",
                    claim_id=claim_id,
                    decision="approve",
                    payout=payout,
                    reason="The claim’s covered.",
                    policy_section="Section 3, Trip Delay",
                ),
                call("pay_claim", claim_id=claim_id, amount=payout),
                AIMessage(content=final),
            ]
        )
    )


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(cli, "backend", lambda: TestClient(app))


def test_run_approves_and_pays():
    final = main.run("CLM-1001", "thread-1", script("CLM-1001", 420.0, "Paid."))
    assert final == "Paid."
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 420.0
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [step["kind"] for step in steps] == [
        "message",
        *["tool_call", "tool_result"] * 5,
        "message",
    ]
    assert steps[0]["text"] == "Reading the claim."
    assert steps[1]["text"] == 'get_claim({"claim_id": "CLM-1001"})'
    assert steps[2]["text"].startswith("get_claim: ")
    assert json.loads(steps[2]["text"].removeprefix("get_claim: "))["story"]
    assert "The claim’s covered." in steps[7]["text"]


def test_run_cannot_pay_over_limit():
    main.run("CLM-1002", "thread-2", script("CLM-1002", 1150.0, "Waiting."))
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_signoff"
    assert claim["payment"] is None
    results = [
        step["text"]
        for step in client.get("/api/claims/CLM-1002/steps").json()
        if step["kind"] == "tool_result"
    ]
    assert results[-1].startswith("pay_claim: Refused with HTTP 403: Payment of")


def test_run_refers_a_claim_left_undecided():
    main.run("CLM-1001", "thread-3", StubModel(messages=iter([AIMessage("Done.")])))
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "refer"
    assert claim["decision"]["reason"] == main.UNDECIDED


class FailingModel(StubModel):
    """A chat model that fails, as a rate-limited model does."""

    def _generate(self, *args, **kwargs):
        raise RuntimeError("Rate limit exceeded")


def test_run_refers_a_claim_when_the_model_fails():
    with pytest.raises(RuntimeError, match="Rate limit"):
        main.run("CLM-1001", "thread-4", FailingModel(messages=iter([])))
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["decision"]["decision"] == "refer"
    assert claim["payment"] is None


def test_system_prompt():
    prompt = main.system_prompt()
    assert client.get("/api/instructions").json()["text"] in prompt
    assert client.get("/api/policy-wording").json()["text"] in prompt


def test_cli_runs_waiting_claims_in_order(monkeypatch, capsys):
    client.post("/api/claims/CLM-1001/start")
    ran = []
    monkeypatch.setattr(cli, "run", lambda claim_id, thread_id: ran.append(claim_id))
    cli.main([])
    assert ran == [f"CLM-{number}" for number in range(1002, 1026)]
    assert "CLM-1002: no decision, waiting" in capsys.readouterr().out


def test_cli_runs_one_claim(monkeypatch, capsys):
    def decide(claim_id, thread_id):
        main.run(claim_id, thread_id, script(claim_id, 420.0, "Paid."))

    monkeypatch.setattr(cli, "run", decide)
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == "CLM-1001: approve, $420.00, decided\n"
    assert client.get("/api/claims/CLM-1002").json()["status"] == "waiting"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().max_retries == 10
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
