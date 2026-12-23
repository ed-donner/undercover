"""Direct calls to the app and context layer."""

import json
import os
from typing import Any

from agent import api
from agent.mcp_tools import McpTools, ToolCaller
from agent.routes import Target

CONTEXT_URL = "UNDERCOVER_CONTEXT"
LOCAL_CONTEXT = "http://127.0.0.1:8006/mcp"


class Direct:
    """Call app functions with the API key and context tools over unsigned MCP."""

    def __init__(self, context: ToolCaller | None = None) -> None:
        self.context = context

    def name(self, target: Target, operation: str) -> str:
        return operation

    def call(self, target: Target, operation: str, inputs: dict[str, Any]) -> Any:
        """Send a call to its owning service."""
        if target == Target.APP:
            return getattr(api, operation)(**inputs)
        if operation == "search_documents":
            return api.search_documents(**inputs)
        if operation == "read_section":
            return api.read_section(**inputs)
        if self.context is None:
            url = os.getenv(CONTEXT_URL, LOCAL_CONTEXT)
            self.context = McpTools("The context layer", url)
        return json.loads(self.context.call(operation, inputs))


def from_environment() -> Direct:
    """Build the direct route; its context connection is made on first use."""
    return Direct()
