"""Stand-in claim runs prove both routes keep the same model tools."""

import json
from contextlib import nullcontext
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableLambda

from agent import api, main
from agent.routes import GatewayRefused, Target
from backend import main as backend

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
                decision="refer", payout=0, reason="Section 5 needs review."
            )
        )

    def invoke(self, _messages):
        self.prompts.append(_messages)
        return next(self.replies)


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
            return {"sections": [], "sources": []}
        if operation == "pay_claim" and inputs["amount"] > 1000:
            raise GatewayRefused("Tool Execution Denied: payment over $1,000")
        return getattr(api, operation)(**inputs)


@pytest.fixture
def product(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_API_KEY)
    backend.app.dependency_overrides[backend.get_handler] = lambda: HANDLER
    backend.seed()
    client = TestClient(backend.app, headers={"X-API-Key": TEST_API_KEY})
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


def test_gateway_payment_refusal_is_held_for_handler_signoff(product, monkeypatch):
    raise_limit(2000)
    route = StandInRoute(gateway=True)
    model = ScriptedModel(
        [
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
            )
        ]
    )
    result = run_on_route(product, monkeypatch, route, "CLM-1002", model)
    assert result == "Waiting for handler sign-off."
    assert route.names[-1] == "undercover-app___pay_claim"
    claim = product.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_signoff"
    assert "payment over $1,000" in claim["decision"]["gateway_refusal"]

    paid = product.post("/api/claims/CLM-1002/signoff")
    assert paid.status_code == 200
    assert paid.json()["paid_amount"] == 1500
    assert paid.json()["paid_by"] == HANDLER["name"]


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
    assert any("undercover-app___get_policy" in item for item in claim["activity"])
