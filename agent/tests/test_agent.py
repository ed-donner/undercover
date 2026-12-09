import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main
from backend.main import app
from backend.seed import ensure_database


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture(autouse=True)
def isolated_backend(tmp_path, monkeypatch):
    """Use an isolated SQLite DB and TestClient for every agent test."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "agent.db"))
    ensure_database()
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))


def test_read_tools():
    claim_json = main.get_claim.invoke({"claim_id": "CLM-1001"})
    assert "CLM-1001" in claim_json
    assert "POL-2001" in main.get_policy.invoke({"policy_id": "POL-2001"})
    assert "CUS-3001" in main.get_customer.invoke({"customer_id": "CUS-3001"})
    assert "Trip Delay" in main.get_policy_wording.invoke({})
    missing = main.get_customer.invoke({"customer_id": "CUS-1002"})
    assert "Error 404" in missing
    assert "CUS-1002" in missing


def test_run_approves_and_pays_under_limit():
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {"name": "get_claim", "args": {"claim_id": "CLM-1001"}, "id": "1"},
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "record_decision",
                    "args": {
                        "claim_id": "CLM-1001",
                        "decision": "approve",
                        "payout": 420.0,
                        "rationale": "Covered delay over 6 hours.",
                        "policy_section": "Section 3",
                    },
                    "id": "2",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "pay_claim",
                    "args": {"claim_id": "CLM-1001", "amount": 420.0},
                    "id": "3",
                }
            ],
        ),
        AIMessage(content="Approved and paid $420.00."),
    ]
    reply = main.run("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
    assert "420.00" in reply

    claim = TestClient(app).get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["paid"] is True
    assert len(claim["steps"]) >= 4


def test_run_holds_payment_over_approval_limit():
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "record_decision",
                    "args": {
                        "claim_id": "CLM-1003",
                        "decision": "approve",
                        "payout": 3750.0,
                        "rationale": "Covered emergency medical after deductible.",
                        "policy_section": "Section 7",
                    },
                    "id": "1",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "pay_claim",
                    "args": {"claim_id": "CLM-1003", "amount": 3750.0},
                    "id": "2",
                }
            ],
        ),
        AIMessage(content="Approved for $3,750.00; waiting for sign-off."),
    ]
    reply = main.run("CLM-1003", "thread-2", StubModel(messages=iter(replies)))
    assert "sign-off" in reply

    claim = TestClient(app).get("/api/claims/CLM-1003").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["paid"] is False
    assert any("Payment blocked" in step["detail"] for step in claim["steps"])


def test_cli_single_and_waiting_queue(monkeypatch):
    client = TestClient(app)
    for claim in client.get("/api/claims").json()[2:]:
        client.post(
            f"/api/claims/{claim['claim_id']}/decide",
            json={
                "decision": "refer",
                "payout": 0.0,
                "rationale": "Pre-decided in test.",
                "policy_section": "Section 11",
            },
        )

    assert main.waiting_claim_ids() == ["CLM-1001", "CLM-1002"]

    single_replies = iter([AIMessage(content="Done single.")])
    assert main.run_cli(["CLM-1001"], llm=StubModel(messages=single_replies)) == [
        "Done single."
    ]
    assert main.waiting_claim_ids() == ["CLM-1002"]

    queue_replies = iter([AIMessage(content="Done queue.")])
    assert main.run_cli([], llm=StubModel(messages=queue_replies)) == ["Done queue."]
    assert main.waiting_claim_ids() == []


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
