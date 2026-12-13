from pathlib import Path

import pytest

from agent import api, harness, tools
from agent.tests.stubs import FailingModel, StubModel, claim, script, tool_call


def test_run_decides_a_claim():
    llm = StubModel(messages=iter(script("CLM-1001", "approve", 420.0)))
    assert harness.run_claim("CLM-1001", "t1", llm) == "Done with CLM-1001."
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
    harness.run_claim("CLM-1001", "t1", StubModel(messages=iter(replies)))
    steps = claim("CLM-1001")["steps"]
    reads = [s["text"] for s in steps if s["kind"] == "read"]
    assert reads == ["Claims manual, 9. Repeat claims", "Policy wording, 3. Trip Delay"]
    assert "404: No section 99" in steps[2]["text"]
    assert claim("CLM-1001")["state"] == "decided"


def test_no_tool_hands_over_a_whole_document():
    names = {t.name for t in tools.CLAIM_TOOLS}
    assert "get_policy_wording" not in names
    assert {"list_sections", "read_section"} <= names


def test_a_model_timeout_is_retried():
    llm = FailingModel(messages=iter(script("CLM-1001", "approve", 420.0)))
    harness.run_claim("CLM-1001", "t1", llm)
    assert claim("CLM-1001")["state"] == "decided"


def test_payment_is_blocked_for_a_large_approval():
    llm = StubModel(messages=iter(script("CLM-1003", "approve", 1250.0)))
    harness.run_claim("CLM-1003", "t1", llm)
    result = claim("CLM-1003")
    assert result["state"] == "awaiting_sign_off"
    assert result["paid"] is None


def test_a_refused_payment_goes_back_to_the_model():
    replies = [
        tool_call("pay_claim", claim_id="CLM-1003", amount=5),
        *script("CLM-1003", "decline", 0, pay=False),
    ]
    llm = StubModel(messages=iter(replies))
    harness.run_claim("CLM-1003", "t1", llm)
    assert claim("CLM-1003")["state"] == "decided"
    assert claim("CLM-1003")["paid"] is None


def test_read_tools():
    assert tools.get_claim.invoke({"claim_id": "CLM-1001"})["customer_id"]
    assert tools.get_policy.invoke({"policy_id": "POL-2001"})["plan"] == "premium"
    assert tools.get_plan.invoke({"plan": "premium"})["deductible"] == 50
    assert tools.get_customer.invoke({"customer_id": "CUS-3001"})["name"]
    assert tools.list_sections.invoke({"document": "claims-manual"})[0]["number"] == "1"
    assert tools.read_section.invoke(
        {"document": "claims-manual", "section": "9"}
    ).startswith("Claims manual, 9. Repeat claims")


def test_agent_reaches_data_only_through_the_api():
    for path in Path(api.__file__).parent.glob("*.py"):
        assert "data/" not in path.read_text()
        assert "evals" not in path.read_text()


def test_backend_paths_live_only_in_the_api_module():
    for path in Path(api.__file__).parent.glob("*.py"):
        if path.name != "api.py":
            assert "httpx" not in path.read_text(), path.name
            assert '"/' not in path.read_text(), path.name


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = harness.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert harness.model().model_name == "openrouter/free"


def test_a_backend_error_is_an_api_error():
    with pytest.raises(api.ApiError, match="404: No customer CLM-1001"):
        tools.get_customer.invoke({"customer_id": "CLM-1001"})
