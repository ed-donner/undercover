"""Tests for the local and AgentCore Runtime invocation routes."""

import json

import httpx
import pytest
from botocore.config import Config
from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    HTTPClientError,
)
from botocore.exceptions import (
    ConnectionError as BotocoreConnectionError,
)

from backend import agent_client


def test_local_invocation_sends_bearer_key_and_payload(monkeypatch):
    calls = []

    class Response:
        is_error = False
        content = b'{"accepted": true, "run_id": "run-1"}'

    class Client:
        def __init__(self, **kwargs):
            calls.append({"timeout": kwargs["timeout"]})

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, url, **kwargs):
            calls.append({"url": url, **kwargs})
            return Response()

    monkeypatch.delenv("UNDERCOVER_AGENT_RUNTIME", raising=False)
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:8080/")
    monkeypatch.setenv("UNDERCOVER_API_KEY", "test-key")
    monkeypatch.setattr(agent_client.httpx, "Client", Client)
    payload = {"operation": "start_dispatch", "agents": 5}

    assert agent_client.invoke_agent(payload) == {"accepted": True, "run_id": "run-1"}
    assert calls[-1]["url"] == "http://127.0.0.1:8080/invocations"
    assert calls[-1]["json"] == payload
    assert calls[-1]["headers"] == {"Authorization": "Bearer test-key"}
    assert calls[-2]["timeout"].read == 10


def test_local_invocation_distinguishes_refusal_connection_and_uncertain_reply(
    monkeypatch,
):
    class Response:
        is_error = False

        def __init__(self, content, status_code=200):
            self.content = content
            self.status_code = status_code
            self.text = content.decode("utf-8", errors="replace")

        def json(self):
            return json.loads(self.content)

    class Client:
        response: Response | Exception | None = None

        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, *_args, **_kwargs):
            if isinstance(self.response, Exception):
                raise self.response
            assert self.response is not None
            return self.response

    monkeypatch.delenv("UNDERCOVER_AGENT_RUNTIME", raising=False)
    monkeypatch.setattr(agent_client.httpx, "Client", Client)
    Client.response = Response(b'{"refused": "A dispatch is already running"}')
    with pytest.raises(agent_client.AgentRefused, match="already running"):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})

    Client.response = httpx.ConnectError("offline")
    with pytest.raises(agent_client.AgentUnavailable):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})

    Client.response = httpx.ReadTimeout("reply timed out")
    with pytest.raises(
        agent_client.AgentOutcomeUnknown, match="may still be processing"
    ):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})

    Client.response = Response(b'{"accepted":', status_code=200)
    with pytest.raises(agent_client.AgentOutcomeUnknown, match="incomplete"):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})


def test_runtime_invocation_uses_fresh_session_single_attempt_and_timeouts(monkeypatch):
    calls = []

    class Body:
        def read(self):
            return b'{"accepted": true, "status": "in_progress"}'

    class Client:
        def invoke_agent_runtime(self, **kwargs):
            calls.append(kwargs)
            return {"statusCode": 200, "response": Body()}

    def create_client(service, **kwargs):
        calls.append({"service": service, **kwargs})
        return Client()

    monkeypatch.setenv(
        "UNDERCOVER_AGENT_RUNTIME", "arn:aws:bedrock-agentcore:region:1:runtime/test"
    )
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    monkeypatch.setattr(agent_client.boto3, "client", create_client)
    payload = {"operation": "resume_claim", "claim_id": "CLM-1001"}

    assert agent_client.invoke_agent(payload) == {
        "accepted": True,
        "status": "in_progress",
    }
    client_options = calls[0]
    request = calls[1]
    assert client_options["service"] == "bedrock-agentcore"
    assert client_options["region_name"] == "us-west-2"
    config = client_options["config"]
    assert isinstance(config, Config)
    config_options = vars(config)
    assert config_options["connect_timeout"] == 5
    assert config_options["read_timeout"] == 20
    assert config_options["retries"]["total_max_attempts"] == 1
    assert request["agentRuntimeArn"].endswith("runtime/test")
    assert len(request["runtimeSessionId"]) >= 33
    assert request["payload"] == json.dumps(payload).encode("utf-8")
    assert request["contentType"] == "application/json"
    assert request["accept"] == "application/json"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            EndpointConnectionError(endpoint_url="https://runtime.invalid"),
            agent_client.AgentUnavailable,
        ),
        (
            BotocoreConnectionError(error="offline"),
            agent_client.AgentUnavailable,
        ),
        (
            ConnectTimeoutError(endpoint_url="https://runtime.invalid"),
            agent_client.AgentUnavailable,
        ),
        (
            ClientError({"Error": {"Message": "Access denied"}}, "InvokeAgentRuntime"),
            agent_client.AgentRejected,
        ),
    ],
)
def test_runtime_connection_and_error_replies_are_not_retried(
    monkeypatch, error, expected
):
    calls = []

    class Client:
        def invoke_agent_runtime(self, **_kwargs):
            calls.append("invoke")
            raise error

    def create_client(_service, **_kwargs):
        return Client()

    monkeypatch.setenv(
        "UNDERCOVER_AGENT_RUNTIME", "arn:aws:bedrock-agentcore:region:1:runtime/test"
    )
    monkeypatch.setattr(agent_client.boto3, "client", create_client)
    with pytest.raises(expected):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})
    assert calls == ["invoke"]


def test_runtime_truncated_reply_keeps_the_outcome_unknown(monkeypatch):
    class Body:
        def read(self):
            return b'{"accepted":'

    class Client:
        def invoke_agent_runtime(self, **_kwargs):
            return {"statusCode": 200, "response": Body()}

    monkeypatch.setenv("UNDERCOVER_AGENT_RUNTIME", "runtime-arn")
    monkeypatch.setattr(
        agent_client.boto3, "client", lambda *_args, **_kwargs: Client()
    )
    with pytest.raises(agent_client.AgentOutcomeUnknown, match="incomplete"):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})


def test_runtime_read_timeout_keeps_the_outcome_unknown(monkeypatch):
    class Body:
        def read(self):
            raise HTTPClientError(error="reply timed out")

    class Client:
        def invoke_agent_runtime(self, **_kwargs):
            return {"statusCode": 200, "response": Body()}

    monkeypatch.setenv("UNDERCOVER_AGENT_RUNTIME", "runtime-arn")
    monkeypatch.setattr(
        agent_client.boto3, "client", lambda *_args, **_kwargs: Client()
    )
    with pytest.raises(
        agent_client.AgentOutcomeUnknown, match="may still be processing"
    ):
        agent_client.invoke_agent({"operation": "start_dispatch", "agents": 2})
