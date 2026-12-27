"""The agent harness: the model, the middleware and the loop that runs an agent.

Nothing here knows about claims. The harness retries what fails for a moment, tells
the model when a tool refuses, and can check the agent's work before it finishes.
"""

import os
from collections.abc import Callable, Sequence
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelRetryMiddleware,
    ToolCallRequest,
    ToolRetryMiddleware,
    hook_config,
    wrap_tool_call,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, ToolException
from langchain_openai import ChatOpenAI
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic import SecretStr

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
RETRIES = 3
RETRY_DELAY = 1.0

Agent = CompiledStateGraph[Any, Any, Any, Any]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=120,
        max_retries=10,  # rides out OpenRouter's per-minute rate limits
    )


@wrap_tool_call
def tell_the_model(
    request: ToolCallRequest,
    handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
) -> ToolMessage | Command[Any]:
    """Give the model a tool's refusal as the tool's result, so it can act on it."""
    try:
        return handler(request)
    except ToolException as refusal:
        call = request.tool_call
        return ToolMessage(
            str(refusal), tool_call_id=call["id"], name=call["name"], status="error"
        )


def retries() -> list[AgentMiddleware[Any, Any]]:
    """Retry a failed model call, and a tool that can't reach its service."""
    return [
        ModelRetryMiddleware(
            max_retries=RETRIES, on_failure="error", initial_delay=RETRY_DELAY
        ),
        ToolRetryMiddleware(
            max_retries=RETRIES,
            retry_on=(httpx.TransportError,),
            on_failure="error",
            initial_delay=RETRY_DELAY,
        ),
    ]


class CheckBeforeFinishing(AgentMiddleware[AgentState[Any], Any]):
    """When the agent tries to finish, send it back if the check finds work left.

    The check gets the run's context and returns a reminder, or None to let the
    agent finish. The agent is sent back at most `limit` times.
    """

    def __init__(self, check: Callable[[Any], str | None], limit: int) -> None:
        super().__init__()
        self.check = check
        self.limit = limit
        self.reminders = 0

    @hook_config(can_jump_to=["model"])
    def after_model(
        self, state: AgentState[Any], runtime: Runtime[Any]
    ) -> dict[str, Any] | None:
        """When the agent answers without a tool call, check before it finishes."""
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        if self.reminders >= self.limit:
            return None
        reminder = self.check(runtime.context)
        if reminder is None:
            return None
        self.reminders += 1
        return {"messages": [HumanMessage(reminder)], "jump_to": "model"}


def build_agent(
    instructions: str,
    tools: Sequence[BaseTool],
    context_schema: type,
    middleware: Sequence[AgentMiddleware[Any, Any]] = (),
    llm: BaseChatModel | None = None,
) -> Agent:
    """Build an agent on the harness, with its own tools and middleware."""
    return create_agent(
        llm or model(),
        tools=tools,
        system_prompt=instructions,
        context_schema=context_schema,
        middleware=[*retries(), tell_the_model, *middleware],
    )


def run_agent(
    agent: Agent,
    request: str,
    context: object,
    config: RunnableConfig,
    on_message: Callable[[BaseMessage], None],
) -> str:
    """Run an agent on a request, handing on each new message, and return its answer.

    The config's recursion_limit is the agent's step limit.
    """
    answer = ""
    for update in agent.stream(
        {"messages": [HumanMessage(request)]},
        config=config,
        context=context,
        stream_mode="updates",
    ):
        for node in update.values():
            for message in (node or {}).get("messages", []):
                on_message(message)
                if isinstance(message, AIMessage) and not message.tool_calls:
                    answer = message.text
    return answer
