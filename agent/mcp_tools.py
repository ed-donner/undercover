"""Synchronous access to stateless MCP tools over streamable HTTP."""

import asyncio
from collections.abc import Coroutine
from typing import Any, Protocol

import httpx
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.sessions import StreamableHttpConnection

SERVER = "server"


class ToolCaller(Protocol):
    """The operation needed to call one listed MCP tool."""

    def call(self, name: str, inputs: dict[str, Any]) -> str:
        """Call a tool and return its text response."""
        ...


def run_async[T](work: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine on a disposable loop without altering this thread's loop."""
    with asyncio.Runner(loop_factory=asyncio.new_event_loop) as runner:
        return runner.run(work)


class McpTools:
    """A listed set of MCP tools; each stateless call gets its own session."""

    def __init__(self, server: str, url: str, auth: httpx.Auth | None = None) -> None:
        """List a server's tools, or report that the service is unavailable."""
        connection = StreamableHttpConnection(transport="streamable_http", url=url)
        if auth is not None:
            connection["auth"] = auth
        client = MultiServerMCPClient({SERVER: connection}, handle_tool_errors=False)
        try:
            tools = run_async(client.get_tools())
        except* httpx.TransportError:
            raise ConnectionError(f"{server} isn't answering at {url}") from None
        self.tools = {tool.name: tool for tool in tools}

    def call(self, name: str, inputs: dict[str, Any]) -> str:
        """Call one listed tool and return its text blocks."""
        content = run_async(self.tools[name].ainvoke(inputs))
        if isinstance(content, str):
            return content
        return "".join(block["text"] for block in content)
