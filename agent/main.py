"""The UnderCover Agent."""

import json
import os
from typing import Any

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent.tools import TOOLS, send

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
# OpenRouter limits some accounts and models to 20 requests a minute; ten retries
# with backoff wait out the rest of the minute instead of failing the run.
MODEL_RETRIES = 10
# OpenRouter reserves credit for the longest reply a request could return, which is
# 65,536 tokens uncapped. A decision needs far less, even with low reasoning.
MODEL_MAX_TOKENS = 4096


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        max_retries=MODEL_RETRIES,
        max_completion_tokens=MODEL_MAX_TOKENS,
    )


def steps(message: BaseMessage) -> list[tuple[str, str, str]]:
    """Turn a message from the run into steps: (kind, title, detail)."""
    if isinstance(message, ToolMessage):
        return [("tool_result", message.name or "tool", str(message.text))]
    found = [("message", "Agent", str(message.text))] if message.text else []
    if isinstance(message, AIMessage):
        found += [
            ("tool_call", call["name"], json.dumps(call["args"]))
            for call in message.tool_calls
        ]
    return found


def record(claim_id: str, thread_id: str, kind: str, title: str, detail: str) -> None:
    """Post one step to the backend, for the dashboard to show."""
    send(
        "POST",
        f"/api/claims/{claim_id}/steps",
        {"thread_id": thread_id, "kind": kind, "title": title, "detail": detail},
    )


def messages(update: dict[str, Any]) -> list[BaseMessage]:
    """Return the new messages in one streamed update of the run."""
    return [m for node in update.values() for m in (node or {}).get("messages", [])]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim to a decision and return the agent's final reply."""
    send("POST", f"/api/claims/{claim_id}/start")
    instructions = send("GET", "/api/instructions")["instructions"]
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    reply = ""
    try:
        for update in agent.stream(
            {
                "messages": [
                    {"role": "user", "content": f"Please decide claim {claim_id}."}
                ]
            },
            config={"configurable": {"thread_id": thread_id}},
            stream_mode="updates",
        ):
            for message in messages(update):
                for step in steps(message):
                    record(claim_id, thread_id, *step)
                if isinstance(message, AIMessage) and message.text:
                    reply = str(message.text)
    except Exception as error:
        record(claim_id, thread_id, "error", "The run failed", str(error))
        raise
    return reply
