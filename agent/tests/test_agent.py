"""Exercise the tool-calling loop through the backend, without real models."""

import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from langchain_core.messages import AIMessage

from agent import main
from agent.tests.stubs import StubModel, call, scripted
from agent.tools import claim_tools


@pytest.mark.parametrize(
    ("outcome", "payout"),
    [
        ("approve", "420.00"),
        ("decline", "0.00"),
        ("refer", "0.00"),
    ],
)
def test_run_reads_evidence_and_saves_outcomes(api, outcome, payout):
    result = main.run("CLM-1001", "thread-1", scripted(payout, outcome))
    assert outcome in result
    detail = api.get("/api/claims/CLM-1001").json()
    assert detail["decision"]["outcome"] == outcome
    assert detail["decision"]["payout"] == payout
    assert len(detail["decision"]["explanation"].split(". ")) == 2
    assert detail["decision"]["policy_references"] == [3, 10]
    assert (detail["payment"] is not None) == (outcome == "approve")
    events = api.get("/api/claims/CLM-1001/activity").json()
    actions = [item["summary"] for item in events if item["kind"] == "tool_action"]
    for path in (
        "/api/claims/CLM-1001",
        "/api/policies/POL-2001",
        "/api/customers/CUS-3001",
        "/api/plans",
        "/api/policy-wording",
    ):
        assert f"GET {path}" in actions
    assert all("Processing complete" not in event["summary"] for event in events)


@pytest.mark.parametrize("try_payment", [False, True])
def test_large_approval_is_unpaid_and_no_signoff_tool(api, try_payment):
    stub = scripted("1000.01")
    if try_payment:
        messages = list(stub.messages)
        messages.insert(-1, call("pay_claim", {"amount": "1000.01"}, 99))
        stub.messages = iter(messages)
        with pytest.raises(httpx.HTTPStatusError):
            main.run("CLM-1001", "thread-1", stub)
    else:
        main.run("CLM-1001", "thread-1", stub)
    detail = api.get("/api/claims/CLM-1001").json()
    assert detail["state"] == "waiting_for_sign_off"
    assert detail["decision"]["outcome"] == "approve"
    assert detail["payment"] is None
    assert not any("sign" in tool.name for tool in claim_tools(api, "CLM-1001", "t"))


@pytest.mark.parametrize(
    ("messages", "error"),
    [
        ([AIMessage(content="Done")], RuntimeError),
        ([call("pay_claim", {"amount": "1"}, 1)], httpx.HTTPStatusError),
    ],
)
def test_failed_run_has_visible_failure_and_no_decision(api, messages, error):
    with pytest.raises(error):
        main.run("CLM-1001", "t", StubModel(messages=iter(messages)))
    detail = api.get("/api/claims/CLM-1001").json()
    assert detail["state"] == "in_progress"
    assert detail["decision"] is None
    assert detail["payment"] is None
    assert api.get("/api/claims/CLM-1001/activity").json()[-1]["kind"] == "run_failure"


def test_interruption_records_failure(api, monkeypatch):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(main, "create_agent", interrupted)
    with pytest.raises(KeyboardInterrupt):
        main.run("CLM-1001", "t", scripted())
    assert api.get("/api/claims/CLM-1001/activity").json()[-1]["kind"] == "run_failure"


def test_instructions_loaded_from_api(api, monkeypatch):
    with api.app.state.store.connect() as db:
        db.execute("""UPDATE records SET data='{"text":"Custom instructions"}'
                   WHERE kind='instructions'""")
    create = main.create_agent
    prompts = []

    def capture(*args, **kwargs):
        prompts.append(kwargs["system_prompt"])
        return create(*args, **kwargs)

    monkeypatch.setattr(main, "create_agent", capture)
    main.run("CLM-1001", "t", scripted())
    assert prompts == ["Custom instructions"]


def test_model_configuration_and_http_client(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    assert main.model().reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    assert main.model().reasoning_effort is None
    monkeypatch.setenv("BACKEND_URL", "http://example.test:8000")
    with main.backend() as client:
        assert str(client.base_url) == "http://example.test:8000"


@pytest.mark.parametrize(
    ("calculation", "payout", "references"),
    [
        (
            "Economy baggage: min(280,150) + min(420,150) + 100 - 50 carrier "
            "- 100 deductible = 250.00; below cap 750",
            "250.00",
            [1, 5, 10],
        ),
        (
            "Premium Electronics Plus: min(1500,1200) + min(400,300) "
            "- 200 carrier - 50 deductible once = 1250.00; below cap 1500",
            "1250.00",
            [1, 5, 8, 10],
        ),
        (
            "Premium trip delay: min(1000 eligible expenses,800 benefit cap) "
            "= 800.00; no deductible",
            "800.00",
            [1, 3, 10],
        ),
    ],
)
def test_wording_calculation_fixtures(api, calculation, payout, references):
    # Synthetic arithmetic fixtures check transmission, not live model accuracy.
    source = api.app.state.store.get_record("claims", "CLM-1001")
    source["story"] = calculation
    source["documents"] = [
        {"name": "Synthetic evidence", "type": "receipt", "content": calculation}
    ]

    with api.app.state.store.connect() as db:
        db.execute(
            "UPDATE records SET data=? WHERE kind='claims' AND id='CLM-1001'",
            (json.dumps(source),),
        )
    main.run(
        "CLM-1001",
        "t",
        scripted(payout, calculation=calculation, references=references),
    )
    decision = api.get("/api/claims/CLM-1001").json()["decision"]
    assert Decimal(decision["payout"]) == Decimal(payout)
    assert decision["calculation"] == calculation
    assert decision["policy_references"] == references


def test_tools_cannot_read_business_files(api, monkeypatch):
    def no_file_read(*args, **kwargs):
        raise AssertionError("Agent must use the backend API")

    monkeypatch.setattr(Path, "read_text", no_file_read)
    main.run("CLM-1001", "api-only", scripted())
    assert api.get("/api/claims/CLM-1001").json()["decision"] is not None


@pytest.mark.parametrize("claim_id", ["CLM-1001", "CLM-1006"])
def test_related_tools_use_assigned_links_even_before_claim_tool_returns(api, claim_id):
    source = api.get(f"/api/claims/{claim_id}").json()["source"]
    tools = {tool.name: tool for tool in claim_tools(api, claim_id, "bound")}
    assert tools["get_policy"].args == {}
    assert tools["get_customer"].args == {}
    stub = scripted("0.00", "refer")
    messages = list(stub.messages)
    messages[:3] = [
        AIMessage(
            content="",
            tool_calls=[
                {"name": name, "args": {}, "id": str(index)}
                for index, name in enumerate(
                    ("get_policy", "get_customer", "get_claim")
                )
            ],
        )
    ]
    stub.messages = iter(messages)
    assert "refer" in main.run(claim_id, "bound", stub)
    actions = [
        event["summary"]
        for event in api.get(f"/api/claims/{claim_id}/activity").json()
        if event["kind"] == "tool_action"
    ]
    assert f"GET /api/policies/{source['policy_id']}" in actions
    assert f"GET /api/customers/{source['customer_id']}" in actions
    assert f"GET /api/policies/{claim_id}" not in actions
    assert f"GET /api/customers/{claim_id}" not in actions


def test_original_incorrect_related_ids_return_not_found(api):
    assert api.get("/api/policies/CLM-1001").status_code == 404
    assert api.get("/api/customers/CLM-1001").status_code == 404


def test_reserved_execution_does_not_start_the_claim_again(api):
    api.post("/api/claims/CLM-1001/start", json={"thread_id": "reserved"})
    assert "approve" in main.run_reserved("CLM-1001", "reserved", scripted())
    events = api.get("/api/claims/CLM-1001/activity").json()
    assert len([event for event in events if event["kind"] == "run_started"]) == 1
    assert api.get("/api/claims/CLM-1001").json()["decision"]["thread_id"] == "reserved"
