import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import claim_worker, client, main
from backend.main import app
from backend.seed import ensure_database


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class FailingModel(GenericFakeChatModel):
    """A chat model that raises an error instead of returning a completion."""

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise RuntimeError("Simulated provider outage")


@pytest.fixture(autouse=True)
def isolated_backend(tmp_path, monkeypatch):
    """Use an isolated SQLite DB and TestClient for every agent test."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "agent.db"))
    ensure_database()
    monkeypatch.setattr(client, "backend", lambda: TestClient(app))


def test_read_and_guidance_tools():
    assert "CLM-1001" in claim_worker.get_claim.invoke({"claim_id": "CLM-1001"})
    assert "POL-2001" in claim_worker.get_policy.invoke({"policy_id": "POL-2001"})
    assert "CUS-3001" in claim_worker.get_customer.invoke({"customer_id": "CUS-3001"})
    assert "section-7" in claim_worker.list_sections.invoke(
        {"doc_name": "claims_manual"}
    )
    assert "Wild animals" in claim_worker.read_section.invoke(
        {"doc_name": "claims_manual", "section_id": "section-7"}
    )
    assert "section-7" in claim_worker.search_guidance.invoke({"query": "wild animal"})
    missing = claim_worker.get_customer.invoke({"customer_id": "CUS-1002"})
    assert "Error 404" in missing


def test_run_logs_sections_read_and_pays_under_limit():
    replies = [
        AIMessage(
            content="",
            tool_calls=[
                {"name": "get_claim", "args": {"claim_id": "CLM-1001"}, "id": "1"},
                {
                    "name": "read_section",
                    "args": {
                        "doc_name": "policy_wording",
                        "section_id": "section-3",
                    },
                    "id": "2",
                },
                {
                    "name": "search_guidance",
                    "args": {"query": "meals without receipts"},
                    "id": "3",
                },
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
                    "id": "4",
                }
            ],
        ),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "pay_claim",
                    "args": {"claim_id": "CLM-1001", "amount": 420.0},
                    "id": "5",
                }
            ],
        ),
        AIMessage(content="Approved and paid $420.00."),
    ]
    summary = main.run("CLM-1001", "thread-1", StubModel(messages=iter(replies)))
    assert summary == "CLM-1001: approve $420.00 (decided)"

    claim = TestClient(app).get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["paid"] is True
    assert any(
        step["step_type"] == "read"
        and step["summary"] == "Read policy_wording section-3"
        for step in claim["steps"]
    )
    assert any(step["step_type"] == "search" for step in claim["steps"])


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
    summary = main.run("CLM-1003", "thread-2", StubModel(messages=iter(replies)))
    assert summary == "CLM-1003: approve $3,750.00 (waiting_for_sign_off)"

    claim = TestClient(app).get("/api/claims/CLM-1003").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["paid"] is False
    assert "Error 409" in main.run(
        "CLM-1003", "thread-dup", StubModel(messages=iter([]))
    )


def test_failure_requeues_then_leaves_for_handler():
    bad = FailingModel(messages=iter([]))
    first = main.run("CLM-1005", "t-fail-1", bad)
    assert "waiting, attempt 1" in first
    assert TestClient(app).get("/api/claims/CLM-1005").json()["status"] == "waiting"

    # Exiting without calling record_decision also counts as a failure
    no_decision = StubModel(messages=iter([AIMessage(content="Stopped early.")]))
    second = main.run("CLM-1005", "t-fail-2", no_decision)
    assert "left_for_handler, attempt 2" in second
    assert (
        TestClient(app).get("/api/claims/CLM-1005").json()["status"]
        == "left_for_handler"
    )


def test_model_selection(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default_llm = main.model()
    assert getattr(default_llm, "model", None) == "gemini-2.5-flash"

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or-key")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    override_llm = main.model()
    assert getattr(override_llm, "model_name", None) == "openrouter/free"
