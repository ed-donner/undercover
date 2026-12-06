import json

from agent import main
from agent.tests.conftest import StubModel, call, script, stub
from backend.main import app


def claim(backend, claim_id="CLM-1001"):
    return backend.get(f"/api/claims/{claim_id}").json()


def test_tools_are_backend_operations():
    operations = {
        op["operationId"]
        for path in app.openapi()["paths"].values()
        for op in path.values()
    }
    names = [t.name for t in main.TOOLS]
    assert names == ["get_claim", "get_policy_wording", "record_decision", "pay_claim"]
    assert set(names) <= operations


def test_get_claim_tool_leaves_out_dashboard_fields():
    detail = json.loads(main.get_claim.invoke({"claim_id": "CLM-1001"}))
    assert set(detail) == {"claim", "policy", "plan", "add_ons", "customer"}
    assert detail["claim"]["claim_id"] == "CLM-1001"
    assert "email" not in detail["customer"]


def test_policy_wording_tool():
    assert main.get_policy_wording.invoke({}).startswith("# UnderCover Travel")


def test_run_approves_and_pays(backend):
    model = stub(script("CLM-1001", "approve", 420.0, "Approved for $420.00."))
    assert main.run("CLM-1001", "thread-1", model) == "Approved for $420.00."
    detail = claim(backend)
    assert detail["claim"]["status"] == "decided"
    assert detail["decision"]["payout"] == 420
    assert detail["payment"]["amount"] == 420
    steps = detail["steps"]
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert [(s["kind"], s["name"]) for s in steps] == [
        ("tool_call", "get_claim"),
        ("tool_result", "get_claim"),
        ("tool_call", "get_policy_wording"),
        ("tool_result", "get_policy_wording"),
        ("tool_call", "record_decision"),
        ("tool_result", "record_decision"),
        ("tool_call", "pay_claim"),
        ("tool_result", "pay_claim"),
        ("message", "agent"),
    ]
    assert json.loads(steps[0]["content"]) == {"claim_id": "CLM-1001"}
    assert steps[-1]["content"] == "Approved for $420.00."


def test_system_prompt_comes_from_the_backend(backend):
    model = stub(script("CLM-1001", "decline", 0))
    main.run("CLM-1001", "thread-1", model)
    instructions = backend.get("/api/instructions").json()["text"]
    assert model.prompts
    assert set(model.prompts) == {instructions}


def test_run_declines(backend):
    main.run("CLM-1001", "t", stub(script("CLM-1001", "decline", 0)))
    detail = claim(backend)
    assert detail["claim"]["status"] == "decided"
    assert detail["decision"]["decision"] == "decline"
    assert detail["payment"] is None


def test_payment_over_the_limit_is_refused(backend):
    main.run("CLM-1003", "t", stub(script("CLM-1003", "approve", 1350.0)))
    detail = claim(backend, "CLM-1003")
    assert detail["claim"]["status"] == "awaiting_sign_off"
    assert detail["payment"] is None
    result = next(
        s
        for s in detail["steps"]
        if s["name"] == "pay_claim" and s["kind"] == "tool_result"
    )
    assert "needs a handler's sign-off" in result["content"]


def test_a_rejected_decision_reaches_the_model(backend):
    replies = [
        call(
            "record_decision",
            claim_id="CLM-1001",
            decision="approve",
            payout=0,
            reason="r",
            policy_section="s",
        ),
        *script("CLM-1001", "refer", 0)[2:],
    ]
    main.run("CLM-1001", "t", StubModel(messages=iter(replies)))
    detail = claim(backend)
    assert detail["steps"][1]["content"].startswith("Refused:")
    assert detail["decision"]["decision"] == "refer"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None
