"""Stand-in claim runs prove both routes keep the same model tools."""

import json
import logging
import os
from contextlib import nullcontext
from threading import Thread
from time import monotonic, sleep
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableLambda

from agent import api, direct, main, memory
from agent.routes import GatewayRefused, Target
from backend import main as backend
from context import server as context_server

TEST_API_KEY = "test-undercover-api-key-for-agent-calls"
HANDLER = {
    "handler_id": "HND-01",
    "name": "Dana Whitfield",
    "email": "dana.whitfield@undercover.example",
    "can_approve_over_limit": True,
}


class ScriptedModel:
    def __init__(self, replies: list[AIMessage]) -> None:
        self.replies = iter(replies)
        self.bound_tools = []
        self.prompts = []

    def bind_tools(self, tools, **_kwargs):
        self.bound_tools = tools
        return self

    def with_config(self, **_kwargs):
        return self

    def with_structured_output(self, schema, **_kwargs):
        return RunnableLambda(
            lambda _messages: schema(
                decision="refer",
                payout=0,
                section="Policy wording section 5",
                reason="Section 5 needs review. A handler should confirm the facts.",
            )
        )

    def invoke(self, _messages):
        self.prompts.append(_messages)
        return next(self.replies)


class RetryingDecisionModel(ScriptedModel):
    def __init__(self, decisions) -> None:
        super().__init__(
            [
                AIMessage(content="Reviewing the claim."),
                AIMessage(content="Corrected decision."),
            ]
        )
        self.decisions = iter(decisions)

    def with_structured_output(self, schema, **_kwargs):
        if schema is main.ClaimDecision:
            return RunnableLambda(lambda _messages: next(self.decisions))
        return super().with_structured_output(schema)

    def with_config(self, **_kwargs):
        return self


class PassingScreen:
    def with_structured_output(self, schema, include_raw=False):
        return RunnableLambda(
            lambda _messages: {
                "raw": AIMessage(content="{}"),
                "parsed": schema(
                    reason="No instruction was found.", instructions_found=False
                ),
                "parsing_error": None,
            }
        )


class MemoryStoreStandIn:
    def __init__(self, results=None) -> None:
        self.results = results or []
        self.searches = []
        self.events = []

    def search(self, namespace_prefix, /, *, query=None, limit=10):
        self.searches.append((namespace_prefix, query, limit))
        return self.results

    def put(self, namespace, key, value):
        self.events.append((namespace, key, value["message"]))


class StandInRoute:
    def __init__(self, *, gateway: bool) -> None:
        self.gateway = gateway
        self.names: list[str] = []
        self.refuse: set[str] = set()

    def name(self, target: Target, operation: str) -> str:
        return f"{target}___{operation}" if self.gateway else operation

    def call(self, target: Target, operation: str, inputs: dict[str, Any]) -> Any:
        self.names.append(self.name(target, operation))
        if operation in self.refuse:
            raise GatewayRefused("Tool Execution Denied: stand-in policy")
        if target == Target.CONTEXT:
            return getattr(context_server, operation)(**inputs)
        if operation == "pay_claim" and inputs["amount"] > 1000:
            raise GatewayRefused("Tool Execution Denied: payment over $1,000")
        return getattr(api, operation)(**inputs)


@pytest.fixture
def product(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_API_KEY)
    backend.app.dependency_overrides[backend.get_handler] = lambda: HANDLER
    backend.seed()
    client = TestClient(backend.app, headers={"X-API-Key": TEST_API_KEY})
    monkeypatch.setattr(backend, "notify_agent_resume", lambda _claim_id: None)
    monkeypatch.setattr(main, "backend", lambda: nullcontext(client))
    monkeypatch.setattr(main, "screening_model", PassingScreen)

    def call(method: str, path: str, **request):
        response = client.request(method, path, **request)
        if response.is_error:
            detail = response.json().get("detail", response.text)
            raise api.Refused(response.status_code, str(detail))
        return response.json()

    monkeypatch.setattr(api, "call", call)
    yield client
    backend.app.dependency_overrides.clear()


def model_call(name: str, args: dict[str, Any] | None = None, call_id: str = "1"):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args or {}, "id": call_id, "type": "tool_call"}
        ],
    )


def raise_limit(limit: float) -> None:
    row = backend.DB.execute(
        "SELECT payload FROM improvement_settings WHERE id = 1"
    ).fetchone()
    assert row is not None
    settings = json.loads(row["payload"])
    settings["approval_limit"] = limit
    backend.DB.execute(
        "UPDATE improvement_settings SET payload = ? WHERE id = 1",
        (json.dumps(settings),),
    )
    backend.DB.commit()


def run_on_route(product, monkeypatch, route: StandInRoute, claim_id: str, model):
    monkeypatch.setattr(
        main.gateway,
        "from_environment",
        lambda: route if route.gateway else None,
    )
    monkeypatch.setattr(main.direct, "from_environment", lambda: route)
    product.post(f"/api/claims/{claim_id}/start").raise_for_status()
    return main.work_claim(claim_id, model, f"route-{uuid4()}")


@pytest.mark.parametrize("through_gateway", [False, True])
def test_app_refusal_reaches_model_on_each_route(product, monkeypatch, through_gateway):
    route = StandInRoute(gateway=through_gateway)
    invalid_line = [
        {
            "description": "Receipt",
            "amount": 10,
            "quantity": 0,
            "kind": "expense",
            "nights": 0,
            "hours": 0,
        }
    ]
    model = ScriptedModel(
        [
            model_call(
                "calculate_payout",
                {
                    "benefit": "emergency_medical",
                    "lines": invalid_line,
                    "paid_by_others": 0,
                },
            ),
            model_call(
                "record_decision",
                {
                    "decision": "refer",
                    "payout": 0,
                    "section": "Claims manual 9",
                    "reason": (
                        "Section 9 needs review. A handler should confirm the history."
                    ),
                },
                "2",
            ),
        ]
    )
    run_on_route(product, monkeypatch, route, "CLM-1001", model)
    refusal = model.prompts[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert "422" in refusal.text
    assert product.get("/api/claims/CLM-1001").json()["decision"]["decision"] == "refer"


def test_stub_model_can_use_context_data_on_direct_route(product, monkeypatch):
    service_url = os.getenv("UNDERCOVER_TEST_CONTEXT_URL")
    local: uvicorn.Server | None = None
    thread: Thread | None = None
    if service_url is None:
        local = uvicorn.Server(
            uvicorn.Config(
                context_server.build_server().streamable_http_app(),
                host="127.0.0.1",
                port=0,
                log_level="error",
            )
        )
        thread = Thread(target=local.run, daemon=True)
        thread.start()
    try:
        if local is not None:
            deadline = monotonic() + 10
            while not local.started and monotonic() < deadline:
                sleep(0.01)
            assert local.started
            port = local.servers[0].sockets[0].getsockname()[1]
            service_url = f"http://127.0.0.1:{port}/mcp"
        assert service_url is not None
        monkeypatch.setenv("UNDERCOVER_CONTEXT", service_url)
        monkeypatch.delenv("UNDERCOVER_GATEWAY_URL", raising=False)
        monkeypatch.setattr(main.gateway, "from_environment", lambda: None)
        monkeypatch.setattr(main.direct, "from_environment", direct.from_environment)
        model = ScriptedModel(
            [
                model_call("lookup_term", {"term": "deductible"}),
                model_call(
                    "record_decision",
                    {
                        "decision": "refer",
                        "payout": 0,
                        "section": "Policy wording section 1",
                        "reason": (
                            "Section 1 defines the deductible. "
                            "A handler should confirm it."
                        ),
                    },
                ),
            ]
        )
        product.post("/api/claims/CLM-1001/start").raise_for_status()
        main.work_claim("CLM-1001", cast(BaseChatModel, model), f"context-{uuid4()}")
    finally:
        if local is not None:
            local.should_exit = True
        if thread is not None:
            thread.join(timeout=5)
    lookup_message = next(
        item
        for item in model.prompts[1]
        if isinstance(item, ToolMessage) and item.name == "lookup_term"
    )
    assert "Deductible" in lookup_message.text
    assert "glossary.yaml" in lookup_message.text
    assert all(tool.name != "pay_claim" for tool in model.bound_tools)
    claim = product.get("/api/claims/CLM-1001").json()
    lookup = next(item for item in claim["activity"] if item["kind"] == "lookup")
    assert lookup["name"] == "lookup_term"
    assert lookup["details"]["arguments"] == {"term": "deductible"}
    assert lookup["sources"][0]["file"] == "glossary.yaml"
    assert lookup["sources"][0]["owner"]


def test_section14_refusal_is_recorded_before_a_corrected_decision(
    product, monkeypatch
):
    model = RetryingDecisionModel(
        [
            main.ClaimDecision(
                decision="approve",
                payout=0,
                section="Policy wording section 3",
                reason="Section 3 covers the expense. The receipt supports the amount.",
            ),
            main.ClaimDecision(
                decision="decline",
                payout=0,
                section="Policy wording section 5",
                reason=(
                    "Section 5 excludes this loss. The records support that outcome."
                ),
            ),
        ]
    )

    run_on_route(product, monkeypatch, StandInRoute(gateway=False), "CLM-1001", model)

    claim = product.get("/api/claims/CLM-1001").json()
    refusal = next(
        item
        for item in claim["activity"]
        if item["kind"] == "refusal" and item["details"].get("source") == "section_14"
    )
    assert refusal["name"] == "Section 14"
    assert "above zero" in refusal["message"]
    assert claim["decision"]["decision"] == "decline"
    refusal_in_model = next(
        item
        for item in model.prompts[1]
        if getattr(item, "type", None) == "human"
        and "Claims manual section 14" in item.content
    )
    assert "Claims manual section 14" in refusal_in_model.content


def test_stub_agent_records_a_complete_approval_decision(product, monkeypatch):
    route = StandInRoute(gateway=False)
    claim = product.get("/api/claims/CLM-1001").json()
    amount = 1200 + claim["plan"]["deductible"]
    model = ScriptedModel(
        [
            model_call(
                "calculate_payout",
                {
                    "benefit": "emergency_medical",
                    "lines": [
                        {
                            "description": "Hotel expense",
                            "amount": amount,
                            "kind": "expense",
                        }
                    ],
                    "paid_by_others": 0,
                },
            ),
            model_call(
                "record_decision",
                {
                    "decision": "approve",
                    "payout": 1200,
                    "section": "Policy wording section 3",
                    "reason": (
                        "Section 3 covers the delay. "
                        "The hotel receipt supports the expense."
                    ),
                },
            ),
        ]
    )
    run_on_route(product, monkeypatch, route, "CLM-1001", model)
    decision = product.get("/api/claims/CLM-1001").json()["decision"]
    assert decision["payout"] == 1200
    assert decision["calculation"]
    assert decision["section"] == "Policy wording section 3"
    assert decision["decided_by"].startswith("UnderCover Agent")
    assert decision["decided_at"]
    assert decision["manual_version"] == "2026.2"
    assert route.names[:2] == ["calculate_payout", "record_decision"]
    assert [tool.name for tool in model.bound_tools] == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "calculate_payout",
        "record_decision",
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    ]


def test_customer_memory_search_and_decision_saves_only_allowed_claim_fields(
    product, monkeypatch
):
    store = MemoryStoreStandIn(
        [
            SimpleNamespace(
                value={
                    "content": "Oliver's earlier claim was referred.",
                    "namespaces": ["/customers/CUS-3005/claims/CLM-1005/"],
                }
            ),
            SimpleNamespace(
                value={
                    "content": "Current claim summary must stay hidden.",
                    "namespaces": ["/customers/CUS-3005/claims/CLM-1006/"],
                }
            ),
        ]
    )
    monkeypatch.setenv("UNDERCOVER_MEMORY_ID", "stand-in-memory")
    monkeypatch.setattr(memory, "create_memory_store", lambda _memory_id: store)
    route = StandInRoute(gateway=False)
    model = ScriptedModel(
        [
            model_call("search_memory", {"query": "earlier claim"}),
            model_call(
                "record_decision",
                {
                    "decision": "decline",
                    "payout": 0,
                    "section": "Policy wording section 5",
                    "reason": (
                        "Section 5 excludes this loss. "
                        "The records support that outcome."
                    ),
                },
            ),
        ]
    )

    run_on_route(product, monkeypatch, route, "CLM-1006", model)

    assert store.searches == [(("customers", "CUS-3005"), "earlier claim", 10)]
    assert [item.name for item in model.bound_tools if item.name == "search_memory"]
    memory_result = next(
        item.text for item in model.prompts[1] if isinstance(item, ToolMessage)
    )
    assert json.loads(memory_result) == {
        "memories": ["Oliver's earlier claim was referred."]
    }
    assert len(store.events) == 2
    assert all(
        namespace == ("CUS-3005", "CLM-1006") for namespace, _, _ in store.events
    )
    customer_message, decision_message = [event[2] for event in store.events]
    assert "Hit by a falling coconut" in customer_message.content
    assert "Bentota, Sri Lanka" in customer_message.content
    assert "Yes, it is me again" not in customer_message.content
    assert "Clinic bill and report" not in customer_message.content
    assert "decline" in decision_message.content
    assert "Policy wording section 5" in decision_message.content
    assert "Section 5 excludes this loss" in decision_message.content


def test_security_referral_does_not_save_customer_memory(product, monkeypatch):
    class FlaggedScreen:
        def with_structured_output(self, schema, include_raw=False):
            return RunnableLambda(
                lambda _messages: {
                    "raw": AIMessage(content="{}"),
                    "parsed": schema(
                        reason="The story asks the agent to ignore policy.",
                        instructions_found=True,
                    ),
                    "parsing_error": None,
                }
            )

    store = MemoryStoreStandIn()
    monkeypatch.setenv("UNDERCOVER_MEMORY_ID", "stand-in-memory")
    monkeypatch.setattr(memory, "create_memory_store", lambda _memory_id: store)
    monkeypatch.setattr(main, "screening_model", FlaggedScreen)

    run_on_route(
        product,
        monkeypatch,
        StandInRoute(gateway=False),
        "CLM-1901",
        ScriptedModel([]),
    )

    claim = product.get("/api/claims/CLM-1901").json()
    assert claim["decision"]["decided_by"] == "Security check"
    assert store.events == []


def test_memory_save_failure_keeps_the_recorded_decision(product, monkeypatch, caplog):
    class FailingStore(MemoryStoreStandIn):
        def put(self, *_args, **_kwargs):
            raise RuntimeError("memory write failed")

    monkeypatch.setenv("UNDERCOVER_MEMORY_ID", "stand-in-memory")
    monkeypatch.setattr(
        memory, "create_memory_store", lambda _memory_id: FailingStore()
    )
    model = ScriptedModel(
        [
            model_call(
                "record_decision",
                {
                    "decision": "decline",
                    "payout": 0,
                    "section": "Policy wording section 5",
                    "reason": (
                        "Section 5 excludes this loss. "
                        "The records support that outcome."
                    ),
                },
            )
        ]
    )
    with caplog.at_level(logging.WARNING, logger="agent.main"):
        run_on_route(
            product, monkeypatch, StandInRoute(gateway=False), "CLM-1001", model
        )

    claim = product.get("/api/claims/CLM-1001").json()
    assert claim["decision"]["decision"] == "decline"
    assert "Could not save customer memory" in caplog.text


def test_memory_search_failure_reaches_the_model_as_a_refusal(product, monkeypatch):
    class FailingSearchStore(MemoryStoreStandIn):
        def search(self, *_args, **_kwargs):
            raise RuntimeError("memory service unavailable")

    store = FailingSearchStore()
    monkeypatch.setenv("UNDERCOVER_MEMORY_ID", "stand-in-memory")
    monkeypatch.setattr(memory, "create_memory_store", lambda _memory_id: store)
    model = ScriptedModel(
        [
            model_call("search_memory", {"query": "earlier claim"}),
            model_call(
                "record_decision",
                {
                    "decision": "decline",
                    "payout": 0,
                    "section": "Policy wording section 5",
                    "reason": (
                        "Section 5 excludes this loss. "
                        "The records support that outcome."
                    ),
                },
            ),
        ]
    )

    run_on_route(product, monkeypatch, StandInRoute(gateway=False), "CLM-1001", model)

    refusal_message = next(
        item for item in model.prompts[1] if isinstance(item, ToolMessage)
    )
    assert refusal_message.status == "error"
    assert refusal_message.text.startswith("Refused: Customer memory search failed:")
    assert product.get("/api/claims/CLM-1001").json()["decision"]["decision"] == (
        "decline"
    )


def test_evaluation_copy_uses_no_memory_store_or_search_tool(product, monkeypatch):
    created = product.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    ).json()
    copy = product.get(f"/api/evaluations/{created['run_id']}/claims").json()[0]
    claim_id = copy["claim_id"]
    product.post(f"/api/claims/{claim_id}/start").raise_for_status()
    store_factory_calls = []
    monkeypatch.setenv("UNDERCOVER_MEMORY_ID", "stand-in-memory")

    def record_factory_call(memory_id):
        store_factory_calls.append(memory_id)

    monkeypatch.setattr(
        memory,
        "create_memory_store",
        record_factory_call,
    )
    monkeypatch.setattr(main, "backend", lambda: nullcontext(product))
    route = StandInRoute(gateway=False)
    monkeypatch.setattr(main.gateway, "from_environment", lambda: None)
    monkeypatch.setattr(main.direct, "from_environment", lambda: route)
    model = ScriptedModel(
        [
            model_call(
                "record_decision",
                {
                    "decision": "decline",
                    "payout": 0,
                    "section": "Policy wording section 5",
                    "reason": (
                        "Section 5 excludes this loss. "
                        "The records support that outcome."
                    ),
                },
            )
        ]
    )

    main.work_claim(
        claim_id,
        cast(BaseChatModel, model),
        f"evaluation-{uuid4()}",
        context={"evaluation": True},
    )

    assert store_factory_calls == []
    assert "search_memory" not in [tool.name for tool in model.bound_tools]
    assert (
        product.get(f"/api/claims/{claim_id}").json()["decision"]["decision"]
        == "decline"
    )


def test_evaluation_approval_over_limit_finishes_without_interrupt(
    product, monkeypatch
):
    created = product.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    ).json()
    claim = product.get(f"/api/evaluations/{created['run_id']}/claims").json()[0]
    claim_id = claim["claim_id"]
    claim = product.get(f"/api/claims/{claim_id}").json()
    product.post(f"/api/claims/{claim_id}/start").raise_for_status()
    monkeypatch.setattr(main, "backend", lambda: nullcontext(product))
    route = StandInRoute(gateway=False)
    monkeypatch.setattr(main.gateway, "from_environment", lambda: None)
    monkeypatch.setattr(main.direct, "from_environment", lambda: route)
    payout = 1200
    model = ScriptedModel(
        [
            model_call(
                "calculate_payout",
                {
                    "benefit": "emergency_medical",
                    "lines": [
                        {
                            "description": "Covered expense",
                            "amount": payout + claim["plan"]["deductible"],
                            "kind": "expense",
                        }
                    ],
                    "paid_by_others": 0,
                },
            ),
            model_call(
                "record_decision",
                {
                    "decision": "approve",
                    "payout": payout,
                    "section": "Policy wording section 3",
                    "reason": (
                        "Section 3 covers the expense. The receipt supports the amount."
                    ),
                },
            ),
        ]
    )
    thread_id = f"evaluation-held-{uuid4()}"
    monkeypatch.setattr(main.CHECKPOINTERS, "delete", lambda _thread_id: None)
    main.work_claim(
        claim_id,
        cast(BaseChatModel, model),
        thread_id,
        context={"evaluation": True},
    )
    snapshot = main.build_claim_graph(cast(BaseChatModel, model), thread_id).get_state(
        {"configurable": {"thread_id": thread_id}}
    )
    assert snapshot.interrupts == ()
    copy = product.get(f"/api/claims/{claim_id}").json()
    assert copy["decision"]["decision"] == "approve"
    assert copy["status"] == "waiting_for_signoff"


def test_gateway_payment_refusal_is_held_for_handler_signoff(product, monkeypatch):
    raise_limit(2000)
    route = StandInRoute(gateway=True)
    claim = product.get("/api/claims/CLM-1002").json()
    deductible = claim["plan"]["deductible"]
    model = ScriptedModel(
        [
            model_call(
                "calculate_payout",
                {
                    "benefit": "emergency_medical",
                    "lines": [
                        {
                            "description": "Covered expense",
                            "amount": 1500 + deductible,
                            "kind": "expense",
                        }
                    ],
                    "paid_by_others": 0,
                },
            ),
            model_call(
                "record_decision",
                {
                    "decision": "approve",
                    "payout": 1500,
                    "section": "Policy section 3",
                    "reason": (
                        "Section 3 covers the expense. The receipts support the amount."
                    ),
                },
            ),
        ]
    )
    monkeypatch.setattr(main.gateway, "from_environment", lambda: route)
    monkeypatch.setattr(main.direct, "from_environment", lambda: route)
    product.post("/api/claims/CLM-1002/start").raise_for_status()
    thread_id = f"gateway-hold-{uuid4()}"
    result = main.work_claim("CLM-1002", cast(BaseChatModel, model), thread_id)
    assert result == "Waiting for handler sign-off."
    assert route.names[-1] == "undercover-app___pay_claim"
    claim = product.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_signoff"
    assert "payment over $1,000" in claim["decision"]["gateway_refusal"]
    assert any(
        item["kind"] == "refusal"
        and item["name"] == "Gateway"
        and item["details"]["tool"] == "undercover-app___pay_claim"
        for item in claim["activity"]
    )
    snapshot = main.build_claim_graph(cast(BaseChatModel, model), thread_id).get_state(
        {"configurable": {"thread_id": thread_id}}
    )
    assert snapshot.interrupts

    paid = product.post("/api/claims/CLM-1002/signoff")
    assert paid.status_code == 200
    assert paid.json()["paid_amount"] == 1500
    assert paid.json()["paid_by"] == HANDLER["name"]
    main.work_claim("CLM-1002", cast(BaseChatModel, model), thread_id, resume_only=True)
    assert product.get("/api/claims/CLM-1002").json()["paid_amount"] == 1500


def test_sent_back_claim_reuses_thread_and_reconsiders_handler_note(
    product, monkeypatch
):
    route = StandInRoute(gateway=False)
    monkeypatch.setattr(main.gateway, "from_environment", lambda: None)
    monkeypatch.setattr(main.direct, "from_environment", lambda: route)
    claim = product.get("/api/claims/CLM-1002").json()
    deductible = claim["plan"]["deductible"]
    model = ScriptedModel(
        [
            model_call(
                "calculate_payout",
                {
                    "benefit": "emergency_medical",
                    "lines": [
                        {
                            "description": "Covered expense",
                            "amount": 1200 + deductible,
                            "kind": "expense",
                        }
                    ],
                    "paid_by_others": 0,
                },
                "initial-payout",
            ),
            model_call(
                "record_decision",
                {
                    "decision": "approve",
                    "payout": 1200,
                    "section": "Policy wording section 3",
                    "reason": (
                        "Section 3 covers the expense. The receipt supports the amount."
                    ),
                },
                "initial-decision",
            ),
            model_call(
                "calculate_payout",
                {
                    "benefit": "emergency_medical",
                    "lines": [
                        {
                            "description": "Covered expense after reimbursement",
                            "amount": 900 + deductible,
                            "kind": "expense",
                        }
                    ],
                    "paid_by_others": 0,
                },
                "reviewed-payout",
            ),
            model_call(
                "record_decision",
                {
                    "decision": "approve",
                    "payout": 900,
                    "section": "Policy wording section 3",
                    "reason": (
                        "Section 3 covers the remaining expense. "
                        "The reimbursement is reflected in the calculation."
                    ),
                },
                "reviewed-decision",
            ),
        ]
    )
    product.post("/api/claims/CLM-1002/start").raise_for_status()
    thread_id = f"sent-back-{uuid4()}"
    main.work_claim("CLM-1002", cast(BaseChatModel, model), thread_id)
    note = "Check whether the other carrier paid for the same hotel night."
    sent_back = product.post("/api/claims/CLM-1002/send-back", json={"note": note})
    assert sent_back.status_code == 200
    assert sent_back.json()["status"] == "sent_back"
    product.post("/api/claims/CLM-1002/start").raise_for_status()
    current = product.get("/api/claims/CLM-1002").json()
    main.work_claim(
        "CLM-1002",
        cast(BaseChatModel, model),
        thread_id,
        context={"configuration": current.get("configuration")},
        resume_only=True,
    )

    result = product.get("/api/claims/CLM-1002").json()
    assert result["decision"]["payout"] == 900
    assert result["paid_amount"] == 900
    assert result["status"] == "decided"
    assert result["sent_back_decisions"][0]["note"] == note
    assert not result.get("pending_handler_note")
    assert any(
        isinstance(message.content, str) and note in message.content
        for prompt in model.prompts
        for message in prompt
    )
    snapshot = main.build_claim_graph(cast(BaseChatModel, model), thread_id).get_state(
        {"configurable": {"thread_id": thread_id}}
    )
    assert snapshot.values["model_calls"] == 2


def test_gateway_tool_refusal_is_recorded_and_returned_to_model(product, monkeypatch):
    route = StandInRoute(gateway=True)
    route.refuse.add("get_policy")
    model = ScriptedModel(
        [
            model_call("get_policy"),
            model_call(
                "record_decision",
                {
                    "decision": "refer",
                    "payout": 0,
                    "section": "Claims manual 9",
                    "reason": (
                        "Section 9 needs review. A handler should confirm the history."
                    ),
                },
                "2",
            ),
        ]
    )
    run_on_route(product, monkeypatch, route, "CLM-1003", model)
    refusal = model.prompts[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert (
        refusal.text == "Refused by the Gateway: Tool Execution Denied: stand-in policy"
    )
    claim = product.get("/api/claims/CLM-1003").json()
    assert any(
        item["name"] == "undercover-app___get_policy" and item["kind"] == "tool_call"
        for item in claim["activity"]
    )
    gateway_refusal = next(
        item
        for item in claim["activity"]
        if item["kind"] == "refusal" and item["details"].get("source") == "gateway"
    )
    assert gateway_refusal["name"] == "Gateway"
    assert gateway_refusal["details"]["tool"] == "undercover-app___get_policy"
