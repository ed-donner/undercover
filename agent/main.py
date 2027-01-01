"""The UnderCover Agent."""

import json
import os
from collections.abc import Iterator

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent.tools import make_tools

load_dotenv(override=True)

BACKEND_URL = "http://127.0.0.1:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def steps(message: AnyMessage) -> Iterator[tuple[str, str]]:
    """Turn one message from the agent into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        yield "tool_result", f"{message.name}\n{message.text}"
    elif isinstance(message, AIMessage):
        if message.text:
            yield "message", message.text
        for call in message.tool_calls:
            yield "tool_call", f"{call['name']} {json.dumps(call['args'])}"


def record(
    client: httpx.Client, claim_id: str, thread_id: str, message: AnyMessage
) -> None:
    """Post a message's steps to the backend for the dashboard."""
    for kind, text in steps(message):
        client.post(
            f"/api/claims/{claim_id}/steps",
            json={"thread_id": thread_id, "kind": kind, "text": text},
        ).raise_for_status()


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, recording each step, and return the agent's final reply."""
    with backend() as client:
        instructions = client.get("/api/instructions").raise_for_status().json()
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
        agent = create_agent(
            llm or model(),
            tools=make_tools(client, claim_id),
            system_prompt=instructions["text"],
        )
        reply = ""
        for update in agent.stream(
            {
                "messages": [
                    {"role": "user", "content": f"Please work claim {claim_id}."}
                ]
            },
            config={"configurable": {"thread_id": thread_id}},
            stream_mode="updates",
        ):
            for node in update.values():
                for message in node["messages"]:
                    record(client, claim_id, thread_id, message)
                    if isinstance(message, AIMessage):
                        reply = message.text
        return reply
