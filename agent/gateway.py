"""The signed AgentCore Gateway route for app and context operations."""

import json
import os
from collections.abc import Generator
from typing import Any, Protocol

import boto3
import httpx
from botocore.auth import SigV4Auth as BotocoreSigV4Auth
from botocore.awsrequest import AWSRequest
from mcp.shared.exceptions import McpError

from agent.mcp_tools import McpTools, ToolCaller
from agent.routes import GatewayRefused, Target

GATEWAY_URL = "UNDERCOVER_GATEWAY_URL"
SERVICE = "bedrock-agentcore"
SEPARATOR = "___"
SIGNATURE_HEADERS = ("Authorization", "X-Amz-Date", "X-Amz-Security-Token")


class AwsSession(Protocol):
    """The boto3 session values needed to sign Gateway requests."""

    @property
    def region_name(self) -> str | None:
        """The session's AWS region."""
        ...

    def get_credentials(self) -> Any:
        """Return the current AWS credentials."""
        ...


class SigV4Auth(httpx.Auth):
    """Sign Gateway requests with the AWS CLI credentials and region."""

    requires_request_body = True

    def __init__(self, session: AwsSession) -> None:
        self.credentials = session.get_credentials()
        self.region = session.region_name

    def auth_flow(
        self, request: httpx.Request
    ) -> Generator[httpx.Request, httpx.Response]:
        headers = {
            "Host": request.url.netloc.decode(),
            "Content-Type": request.headers.get("content-type", ""),
        }
        signed = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers=headers,
        )
        BotocoreSigV4Auth(
            self.credentials.get_frozen_credentials(), SERVICE, self.region
        ).add_auth(signed)
        for name in SIGNATURE_HEADERS:
            if name in signed.headers:
                request.headers[name] = signed.headers[name]
        yield request


class Gateway:
    """The Gateway's tools, listed once when this route is built."""

    def __init__(self, url: str, tools: ToolCaller | None = None) -> None:
        self.tools = tools or McpTools("The Gateway", url, SigV4Auth(boto3.Session()))

    def name(self, target: Target, operation: str) -> str:
        return f"{target}{SEPARATOR}{operation}"

    def call(self, target: Target, operation: str, inputs: dict[str, Any]) -> Any:
        """Call a Gateway tool and preserve Gateway policy refusals."""
        if target == Target.CONTEXT and operation == "search_documents":
            return {
                "policy": self._search_app_document("policy", inputs),
                "manual": self._search_app_document("manual", inputs),
            }
        if target == Target.CONTEXT and operation == "read_section":
            document = inputs["document"]
            source = {"policy_wording": "policy", "claims_manual": "manual"}[document]
            return self._call_tool(
                Target.APP,
                operation,
                {"source": source, "section": str(inputs["number"])},
            )
        return self._call_tool(target, operation, inputs)

    def _search_app_document(self, source: str, inputs: dict[str, Any]) -> Any:
        """Bridge document search until the context target is deployed locally."""
        answer = self._call_tool(
            Target.APP, "search_documents", {"source": source, **inputs}
        )
        return answer["sections"]

    def _call_tool(self, target: Target, operation: str, inputs: dict[str, Any]) -> Any:
        """Call a named MCP operation and parse its JSON response."""
        try:
            answer = self.tools.call(self.name(target, operation), inputs)
        except McpError as error:
            raise GatewayRefused(str(error)) from error
        try:
            return json.loads(answer)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"The Gateway returned invalid JSON for {operation}"
            ) from error


def from_environment() -> Gateway | None:
    """Build the Gateway route from the environment, or return None."""
    url = os.getenv(GATEWAY_URL)
    return Gateway(url) if url else None
