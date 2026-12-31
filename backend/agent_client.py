"""Invoke the local or AgentCore Runtime UnderCover Agent."""

import json
import os
from http import HTTPStatus
from uuid import uuid4

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
)
from botocore.exceptions import (
    ConnectionError as BotocoreConnectionError,
)


class AgentCallError(Exception):
    """Base class for agent invocation outcomes."""


class AgentUnavailable(AgentCallError):
    """The invocation could not connect, so the agent did not take the work."""


class AgentRefused(AgentCallError):
    """The agent returned a refusal before taking the work."""


class AgentRejected(AgentCallError):
    """The invocation endpoint returned an error response."""


class AgentOutcomeUnknown(AgentCallError):
    """The request may have reached the agent, but no complete reply arrived."""


def invoke_agent(payload: dict, timeout: float = 10) -> dict:
    """Send one operation and return its JSON reply without retrying it."""
    runtime_arn = os.getenv("UNDERCOVER_AGENT_RUNTIME")
    if runtime_arn:
        return _invoke_runtime(runtime_arn, payload)
    return _invoke_local(payload, timeout)


def _invoke_local(payload: dict, timeout: float) -> dict:
    url = os.getenv("UNDERCOVER_AGENT", "http://127.0.0.1:8080").rstrip("/")
    headers = {}
    key = os.getenv("UNDERCOVER_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        with httpx.Client(
            timeout=httpx.Timeout(timeout, connect=min(timeout, 5))
        ) as client:
            response = client.post(f"{url}/invocations", json=payload, headers=headers)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout) as error:
        raise AgentUnavailable("The agent service is unavailable") from error
    except httpx.TimeoutException as error:
        raise AgentOutcomeUnknown("The agent may still be processing") from error
    except httpx.HTTPError as error:
        raise AgentOutcomeUnknown("The agent may still be processing") from error
    if response.is_error:
        raise AgentRejected(_response_detail(response))
    return _parse_reply(response.content)


def _invoke_runtime(runtime_arn: str, payload: dict) -> dict:
    config = Config(
        connect_timeout=5,
        read_timeout=20,
        retries={"mode": "standard", "total_max_attempts": 1},
    )
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
    options: dict[str, object] = {"config": config}
    if region:
        options["region_name"] = region
    try:
        client = boto3.client("bedrock-agentcore", **options)
    except BotoCoreError as error:
        raise AgentUnavailable("The AgentCore Runtime is unavailable") from error
    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=runtime_arn,
            runtimeSessionId=f"{uuid4().hex}{uuid4().hex}",
            payload=json.dumps(payload).encode("utf-8"),
            contentType="application/json",
            accept="application/json",
        )
    except (
        BotocoreConnectionError,
        ConnectTimeoutError,
        EndpointConnectionError,
    ) as error:
        raise AgentUnavailable("The AgentCore Runtime is unavailable") from error
    except ClientError as error:
        detail = error.response.get("Error", {}).get("Message", str(error))
        raise AgentRejected(detail) from error
    except BotoCoreError as error:
        raise AgentOutcomeUnknown("The agent may still be processing") from error

    status = response.get("statusCode", 200)
    body = response.get("response")
    try:
        content = body.read() if hasattr(body, "read") else body
    except BotoCoreError as error:
        raise AgentOutcomeUnknown("The agent may still be processing") from error
    if status >= HTTPStatus.BAD_REQUEST:
        raise AgentRejected(_decode_detail(content))
    return _parse_reply(content)


def _parse_reply(content: bytes | str) -> dict:
    try:
        result = json.loads(content)
    except (TypeError, ValueError) as error:
        raise AgentOutcomeUnknown("The agent reply was incomplete") from error
    if not isinstance(result, dict):
        raise AgentOutcomeUnknown("The agent reply was incomplete")
    if result.get("refused"):
        raise AgentRefused(str(result["refused"]))
    if result.get("accepted") is not True:
        raise AgentOutcomeUnknown("The agent reply did not confirm acceptance")
    return result


def _response_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text or f"The agent returned HTTP {response.status_code}"
    return str(body.get("detail", body.get("refused", response.text)))


def _decode_detail(content: bytes | str | None) -> str:
    if not content:
        return "The AgentCore Runtime rejected the request"
    try:
        body = json.loads(content)
    except (TypeError, ValueError):
        return str(content)
    if isinstance(body, dict):
        return str(body.get("detail", body.get("message", body)))
    return str(body)
