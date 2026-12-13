from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class FailingModel(StubModel):
    """A stub model whose first `failures` calls raise a timeout."""

    failures: int = 1

    def _generate(self, *args, **kwargs):
        if self.failures:
            self.failures -= 1
            raise TimeoutError("model timed out")
        return super()._generate(*args, **kwargs)


@pytest.fixture(autouse=True)
def api(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)


def tool_call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": name}])


def script(claim_id, decision, payout, pay=True):
    replies = [
        tool_call("get_claim", claim_id=claim_id),
        tool_call("read_section", document="policy-wording", section="3"),
        tool_call(
            "record_decision",
            claim_id=claim_id,
            decision=decision,
            payout=payout,
            explanation="Covered.",
            policy_section="Section 3",
        ),
    ]
    if pay:
        replies.append(tool_call("pay_claim", claim_id=claim_id, amount=payout))
    return [*replies, AIMessage(content=f"Done with {claim_id}.")]


def claim(claim_id):
    return TestClient(app).get(f"/api/claims/{claim_id}").json()


def test_run_decides_a_claim():
    llm = StubModel(messages=iter(script("CLM-1001", "approve", 420.0)))
    assert main.run("CLM-1001", "t1", llm) == "Done with CLM-1001."
    result = claim("CLM-1001")
    assert result["state"] == "decided"
    assert result["paid"] == 420.0
    kinds = [s["kind"] for s in result["steps"]]
    assert kinds == ["tool", "read", "tool", "tool", "reply"]
    assert result["steps"][0]["text"].startswith("get_claim")
    assert result["steps"][1]["text"] == "Policy wording, 3. Trip Delay"


def test_reading_the_manual_is_recorded():
    replies = [
        tool_call("list_sections", document="claims-manual"),
        tool_call("read_section", document="claims-manual", section="9"),
        tool_call("read_section", document="claims-manual", section="99"),
        *script("CLM-1001", "refer", 0, pay=False),
    ]
    main.run("CLM-1001", "t1", StubModel(messages=iter(replies)))
    steps = claim("CLM-1001")["steps"]
    reads = [s["text"] for s in steps if s["kind"] == "read"]
    assert reads == ["Claims manual, 9. Repeat claims", "Policy wording, 3. Trip Delay"]
    assert "404: No section 99" in steps[2]["text"]
    assert claim("CLM-1001")["state"] == "decided"


def test_no_tool_hands_over_a_whole_document():
    names = {t.name for t in main.TOOLS}
    assert "get_policy_wording" not in names
    assert {"list_sections", "read_section"} <= names


def test_a_model_timeout_is_retried():
    llm = FailingModel(messages=iter(script("CLM-1001", "approve", 420.0)))
    main.run("CLM-1001", "t1", llm)
    assert claim("CLM-1001")["state"] == "decided"


def test_payment_is_blocked_for_a_large_approval():
    llm = StubModel(messages=iter(script("CLM-1003", "approve", 1250.0)))
    main.run("CLM-1003", "t1", llm)
    result = claim("CLM-1003")
    assert result["state"] == "awaiting_sign_off"
    assert result["paid"] is None


def test_pay_claim_reports_a_refusal():
    main.call("POST", "/api/claims/CLM-1003/start")
    assert main.pay_claim.invoke({"claim_id": "CLM-1003", "amount": 5}).startswith(
        "Refused"
    )


def test_read_tools():
    assert main.get_claim.invoke({"claim_id": "CLM-1001"})["customer_id"]
    assert main.get_policy.invoke({"policy_id": "POL-2001"})["plan"] == "premium"
    assert main.get_plan.invoke({"plan": "premium"})["deductible"] == 50
    assert main.get_customer.invoke({"customer_id": "CUS-3001"})["name"]
    assert main.list_sections.invoke({"document": "claims-manual"})[0]["number"] == "1"
    assert main.read_section.invoke(
        {"document": "claims-manual", "section": "9"}
    ).startswith("Claims manual, 9. Repeat claims")


def test_cli_works_the_waiting_queue_in_order(capsys):
    main.call("POST", "/api/claims/CLM-1002/start")
    replies = script("CLM-1001", "approve", 420.0) + script(
        "CLM-1003", "decline", 0, False
    )
    cli.main(["CLM-1001", "CLM-1003"], StubModel(messages=iter(replies)))
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001: approve $420.00 (decided)",
        "CLM-1003: decline $0.00 (decided)",
    ]


def test_cli_without_arguments_skips_claims_that_are_not_waiting(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(cli, "run", lambda claim_id, *_: ran.append(claim_id))
    main.call("POST", "/api/claims/CLM-1002/start")
    cli.main([])
    assert len(ran) == 24
    assert ran == sorted(ran)
    assert "CLM-1002" not in ran
    assert "no decision" in capsys.readouterr().out


def test_agent_reaches_data_only_through_the_api():
    for path in Path(main.__file__).parent.glob("*.py"):
        assert "data/" not in path.read_text()
        assert "evals" not in path.read_text()


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_tool_errors_go_back_to_the_model():
    result = main.get_customer.run({"customer_id": "CLM-1001"})
    assert result == "404: No customer CLM-1001"
