from pathlib import Path

from langchain_core.messages import AIMessage

from agent import api, main
from agent.__main__ import main as cli
from agent.tests.conftest import StubModel


def call(name, args, call_id="1"):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def decision(payout, verdict="approve"):
    return call(
        "record_decision",
        {
            "claim_id": "CLM-1001",
            "decision": verdict,
            "payout": payout,
            "reason": "Covered delay with receipts.",
            "policy_section": "3. Trip Delay",
        },
    )


def new_run():
    return api.post("/api/runs", {"cap": 25})["run_id"]


def stub(*replies):
    return StubModel(messages=iter(replies))


def test_full_run_records_decision_and_payment():
    llm = stub(
        call("get_claim", {"claim_id": "CLM-1001"}),
        call("get_policy", {"policy_id": "POL-2001"}),
        call("get_customer", {"customer_id": "CUS-3001"}),
        call("get_policy_wording", {}),
        decision(420.0),
        call("pay_claim", {"claim_id": "CLM-1001", "amount": 420.0}),
        AIMessage(content="Approved and paid $420.00."),
    )
    assert (
        main.run("CLM-1001", "thread-1", new_run(), llm) == "Approved and paid $420.00."
    )
    claim = api.get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["decision"] == "approve"
    assert claim["paid_amount"] == 420.0
    steps = api.get("/api/claims/CLM-1001/steps")
    calls = [s["text"] for s in steps if s["kind"] == "tool_call"]
    assert calls[0] == "get_claim(claim_id=CLM-1001)"
    assert len(calls) == 6
    assert steps[-1]["kind"] == "thinking"


def test_payment_over_limit_is_refused():
    llm = stub(
        decision(1250.0),
        call("pay_claim", {"claim_id": "CLM-1001", "amount": 1250.0}),
        AIMessage(content="Approved; waiting for sign-off."),
    )
    main.run("CLM-1001", "thread-2", new_run(), llm)
    claim = api.get("/api/claims/CLM-1001")
    assert claim["status"] == "awaiting_signoff"
    assert claim["paid_amount"] is None
    results = [s["text"] for s in api.get("/api/claims/CLM-1001/steps")]
    assert any("sign-off" in text for text in results)


def test_no_decision_becomes_a_referral():
    main.run(
        "CLM-1001", "thread-3", new_run(), stub(AIMessage(content="I am not sure."))
    )
    claim = api.get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["decision"] == "refer"
    assert claim["reason"] == "The agent did not reach a decision."


def test_cli_works_waiting_claims_in_order(monkeypatch, capsys):
    worked: list[str] = []

    def fake_run(claim_id, thread_id, run_id):
        worked.append(claim_id)
        api.post(f"/api/claims/{claim_id}/start", {"run_id": run_id})
        api.post(f"/api/claims/{claim_id}/decision", main.NO_DECISION)

    monkeypatch.setattr("agent.__main__.run", fake_run)
    cli(["CLM-1002"])
    assert "CLM-1002: refer $0.00 (decided)" in capsys.readouterr().out
    cli([])
    assert worked[:3] == ["CLM-1002", "CLM-1001", "CLM-1003"]
    assert len(worked) == 25


def test_agent_reaches_only_the_backend(monkeypatch):
    monkeypatch.undo()
    assert str(api.backend().base_url) == "http://localhost:8000"
    for source in Path("agent").glob("*.py"):
        assert "data/" not in source.read_text()


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_wrong_id_goes_back_to_the_model():
    llm = stub(
        call("get_customer", {"customer_id": "CLM-1001"}),
        AIMessage(content="That id was wrong."),
    )
    main.run("CLM-1001", "thread-4", new_run(), llm)
    results = [s["text"] for s in api.get("/api/claims/CLM-1001/steps")]
    assert "get_customer: " + '{"detail":"No customer CLM-1001"}' in results
