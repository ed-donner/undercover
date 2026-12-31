"""Tests for direct and Gateway routes used by claim tools."""

import asyncio

import httpx
import pytest
from botocore.credentials import Credentials

from agent import direct, gateway
from agent.mcp_tools import run_async
from agent.routes import GatewayRefused, Target
from agent.tools import APP_TOOLS, CONTEXT_TOOLS


class FakeMcpTools:
    def __init__(self, answer: str = '{"ok": true}') -> None:
        self.answer = answer
        self.calls: list[tuple[str, dict]] = []

    def call(self, name: str, inputs: dict) -> str:
        self.calls.append((name, inputs))
        return self.answer


def test_agent_tools_have_shared_names_without_claim_or_customer_ids():
    expected_app = [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "calculate_payout",
        "record_decision",
    ]
    assert [item.name for item in APP_TOOLS] == expected_app
    assert [item.name for item in CONTEXT_TOOLS] == [
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    ]
    hidden = {"claim_id", "policy_id", "customer_id"}
    assert all(not (hidden & set(item.args)) for item in APP_TOOLS)
    assert "decided_by" not in APP_TOOLS[-1].args
    assert "section" in APP_TOOLS[-1].args


def test_gateway_uses_target_tool_names_and_parses_json():
    tools = FakeMcpTools('{"claim_id": "CLM-1001"}')
    route = gateway.Gateway("https://gateway.example/mcp", tools)
    answer = route.call(Target.APP, "get_claim", {"claim_id": "CLM-1001"})
    assert answer == {"claim_id": "CLM-1001"}
    assert tools.calls == [("undercover-app___get_claim", {"claim_id": "CLM-1001"})]
    assert route.name(Target.CONTEXT, "lookup_term") == (
        "undercover-context___lookup_term"
    )


def test_gateway_mcp_refusal_is_a_gateway_refusal(monkeypatch):
    class FakeMcpError(Exception):
        pass

    class RefusingTools:
        def call(self, name: str, inputs: dict) -> str:
            raise FakeMcpError("Tool Execution Denied")

    monkeypatch.setattr(gateway, "McpError", FakeMcpError)
    route = gateway.Gateway("https://gateway.example/mcp", RefusingTools())
    with pytest.raises(GatewayRefused, match="Tool Execution Denied"):
        route.call(Target.APP, "get_policy", {"policy_id": "POL-1"})


def test_direct_route_calls_app_api_by_operation(monkeypatch):
    calls = []

    def get_policy(policy_id: str) -> dict:
        calls.append(("get_policy", policy_id))
        return {"policy_id": policy_id}

    monkeypatch.setattr(direct.api, "get_policy", get_policy)
    route = direct.Direct()
    assert route.call(Target.APP, "get_policy", {"policy_id": "POL-1"}) == {
        "policy_id": "POL-1"
    }
    assert calls == [("get_policy", "POL-1")]
    assert route.name(Target.APP, "get_policy") == "get_policy"


@pytest.mark.parametrize("override", [None, "https://context.example/mcp"])
def test_direct_context_route_uses_unsigned_mcp_at_the_configured_url(
    monkeypatch, override
):
    seen = []

    class ContextTools:
        def __init__(self, server, url, auth=None):
            seen.append((server, url, auth))

        def call(self, name, inputs):
            assert name == "lookup_term"
            assert inputs == {"term": "unattended"}
            return '{"definition": "not accompanied", "sources": []}'

    monkeypatch.setattr(direct, "McpTools", ContextTools)
    if override is None:
        monkeypatch.delenv(direct.CONTEXT_URL, raising=False)
        expected = direct.LOCAL_CONTEXT
    else:
        monkeypatch.setenv(direct.CONTEXT_URL, override)
        expected = override
    route = direct.from_environment()
    result = route.call(Target.CONTEXT, "lookup_term", {"term": "unattended"})
    assert result["definition"] == "not accompanied"
    assert seen == [("The context layer", expected, None)]


def test_gateway_route_is_chosen_from_environment_when_built(monkeypatch):
    urls = []

    class FakeGateway:
        def __init__(self, url):
            urls.append(url)

    monkeypatch.setattr(gateway, "Gateway", FakeGateway)
    monkeypatch.setenv(gateway.GATEWAY_URL, "https://gateway.example/mcp")
    assert isinstance(gateway.from_environment(), FakeGateway)
    assert urls == ["https://gateway.example/mcp"]
    monkeypatch.delenv(gateway.GATEWAY_URL)
    assert gateway.from_environment() is None


def test_sigv4_auth_signs_gateway_requests_with_agentcore_service():
    class Session:
        @property
        def region_name(self):
            return "us-east-1"

        @staticmethod
        def get_credentials():
            return Credentials("test-access", "test-secret")

    session = Session()
    auth = gateway.SigV4Auth(session)
    request = httpx.Request(
        "POST",
        "https://gateway.example/mcp",
        headers={"content-type": "application/json"},
        content=b"{}",
    )
    signed = next(auth.auth_flow(request))
    authorization = signed.headers["Authorization"]
    assert "Credential=test-access/" in authorization
    assert "/us-east-1/bedrock-agentcore/aws4_request" in authorization
    assert signed.headers["X-Amz-Date"]


def test_mcp_loop_does_not_replace_the_calling_threads_event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        assert run_async(asyncio.sleep(0, result="done")) == "done"
        assert asyncio.get_event_loop() is loop
        assert not loop.is_closed()
    finally:
        loop.close()
        asyncio.set_event_loop(None)
