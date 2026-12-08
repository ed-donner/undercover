from pathlib import Path

from langchain_core.messages import AIMessage

from agent import api, main
from agent.tests.conftest import call, decision, new_run, stub


def started():
    api.post("/api/claims/CLM-1001/start", {"run_id": new_run()})
    return "CLM-1001"


def test_full_run_records_decision_and_payment():
    llm = stub(
        call("get_claim", {"claim_id": "CLM-1001"}),
        call("get_policy", {"policy_id": "POL-2001"}),
        call("get_customer", {"customer_id": "CUS-3001"}),
        call("read_section", {"document": "claims_manual", "number": "9"}),
        decision(420.0),
        call("pay_claim", {"claim_id": "CLM-1001", "amount": 420.0}),
        AIMessage(content="Approved and paid $420.00."),
    )
    assert main.run(started(), "thread-1", llm) == "Approved and paid $420.00."
    claim = api.get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["decision"] == "approve"
    assert claim["paid_amount"] == 420.0
    steps = api.get("/api/claims/CLM-1001/steps")
    calls = [s["text"] for s in steps if s["kind"] == "tool_call"]
    assert calls[0] == "get_claim(claim_id=CLM-1001)"
    assert len(calls) == 6
    assert steps[-1]["kind"] == "thinking"
    reads = [s["text"] for s in steps if s["kind"] == "read"]
    assert reads == ["Claims manual: 9. Repeat claims"]


def test_payment_over_limit_is_refused():
    llm = stub(
        decision(1250.0),
        call("pay_claim", {"claim_id": "CLM-1001", "amount": 1250.0}),
        AIMessage(content="Approved; waiting for sign-off."),
    )
    main.run(started(), "thread-2", llm)
    claim = api.get("/api/claims/CLM-1001")
    assert claim["status"] == "awaiting_signoff"
    assert claim["paid_amount"] is None
    results = [s["text"] for s in api.get("/api/claims/CLM-1001/steps")]
    assert any("sign-off" in text for text in results)


def test_agent_reaches_only_the_backend(monkeypatch):
    monkeypatch.undo()
    assert str(api.backend().base_url) == "http://localhost:8000"
    for source in Path("agent").glob("*.py"):
        assert "data/" not in source.read_text()


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "deepseek/deepseek-v4.1-flash"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_wrong_id_goes_back_to_the_model():
    llm = stub(
        call("get_customer", {"customer_id": "CLM-1001"}),
        AIMessage(content="That id was wrong."),
    )
    main.run(started(), "thread-4", llm)
    results = [s["text"] for s in api.get("/api/claims/CLM-1001/steps")]
    assert "get_customer: " + '{"detail":"No customer CLM-1001"}' in results


def test_sections_a_model_can_look_up():
    llm = stub(
        call("list_sections", {"document": "policy_wording"}),
        call("read_section", {"document": "claims_manual", "number": "99"}),
        AIMessage(content="Done."),
    )
    main.run(started(), "thread-5", llm)
    steps = api.get("/api/claims/CLM-1001/steps")
    results = [s["text"] for s in steps if s["kind"] == "tool_result"]
    assert results[0].startswith('list_sections: [{"number":"1","title":"Your plan"}')
    assert results[1] == 'read_section: {"detail":"No section 99 in claims_manual"}'
    assert not [s for s in steps if s["kind"] == "read"]
