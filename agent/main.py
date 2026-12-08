"""The claim agent: works one claim from a clean start."""

import os
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr

from agent import api
from agent.tools import TOOLS

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
RESULT_PREVIEW = 300
RETRIES = 2
RETRY_DELAY = 1.0
MODEL_CALL_LIMIT = 30
DOCUMENT_TITLES = {"policy_wording": "Policy wording", "claims_manual": "Claims manual"}


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def resilience() -> list[AgentMiddleware[Any, None, Any]]:
    """Retry failed model and tool calls, then raise; stop a runaway agent."""
    return [
        ModelRetryMiddleware(
            max_retries=RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
        ToolRetryMiddleware(
            max_retries=RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
        ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="error"),
    ]


def describe_result(message: ToolMessage) -> tuple[str, str]:
    """Describe a tool result: a section read, or the start of the result."""
    section = message.artifact
    if message.name == "read_section" and section:
        title = DOCUMENT_TITLES[section["document"]]
        return ("read", f"{title}: {section['number']}. {section['title']}")
    return ("tool_result", f"{message.name}: {message.text[:RESULT_PREVIEW]}")


def describe(message: AnyMessage) -> list[tuple[str, str]]:
    """Turn one message into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [describe_result(message)]
    steps: list[tuple[str, str]] = []
    if isinstance(message, AIMessage):
        if message.text:
            steps.append(("thinking", message.text))
        for call in message.tool_calls:
            arguments = ", ".join(f"{k}={v}" for k, v in call["args"].items())
            steps.append(("tool_call", f"{call['name']}({arguments})"))
    return steps


def report(claim_id: str, message: AnyMessage) -> None:
    """Post the steps in one message to the backend."""
    for kind, text in describe(message):
        api.post(f"/api/claims/{claim_id}/steps", {"kind": kind, "text": text})


def run(
    claim_id: str, thread_id: str, run_id: int, llm: BaseChatModel | None = None
) -> str:
    """Work one claim in a run, reporting each step, and return the final reply."""
    api.post(f"/api/claims/{claim_id}/start", {"run_id": run_id})
    instructions = api.get("/api/instructions")["claim"]
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=instructions,
        middleware=resilience(),
        checkpointer=InMemorySaver(),
    )
    reply = ""
    for chunk in agent.stream(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for update in chunk.values():
            for message in (update or {}).get("messages", []):
                report(claim_id, message)
                reply = message.text
    return reply
