"""The UnderCover Agent."""

import json
import os
from collections import defaultdict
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
LABELS = {
    "get_claim": "Reading claim {claim_id}",
    "get_policy": "Reading policy {policy_id}",
    "get_claim_history": "Reading the customer's claim history",
    "get_policy_wording": "Reading the policy wording",
    "record_decision": "Recording the decision: {decision}, {payout}",
    "pay_claim": "Paying {amount}",
}


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def money(value: object) -> str:
    """Format an amount in US dollars."""
    return f"${value:,.2f}" if isinstance(value, int | float) else str(value)


def label(name: str, args: dict[str, Any]) -> str:
    """Describe a tool call in plain words for the handlers."""
    values = {
        key: money(value) if key in {"payout", "amount"} else value
        for key, value in args.items()
    }
    return LABELS.get(name, f"Calling {name}").format_map(defaultdict(str, values))


def record(claim_id: str, kind: str, text: str) -> None:
    """Record a step of the run in the backend."""
    body = {"kind": kind, "text": text}
    send("POST", f"/api/claims/{claim_id}/steps", body).raise_for_status()


def record_message(claim_id: str, message: BaseMessage) -> None:
    """Record what a message from the run shows the agent doing."""
    if isinstance(message, AIMessage):
        if message.text:
            record(claim_id, "reply", message.text)
        for tool_call in message.tool_calls:
            record(claim_id, "action", label(tool_call["name"], tool_call["args"]))
    elif isinstance(message, ToolMessage):
        if message.status == "error":
            record(claim_id, "result", message.text)
        elif message.text.startswith('{"detail":'):
            record(claim_id, "result", str(json.loads(message.text)["detail"]))


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, recording each step, and return the agent's final reply."""
    instructions = send("GET", "/api/instructions").raise_for_status().json()["text"]
    start = {"thread_id": thread_id}
    send("POST", f"/api/claims/{claim_id}/start", start).raise_for_status()
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in (node or {}).get("messages", []):
                record_message(claim_id, message)
                if isinstance(message, AIMessage) and message.text:
                    reply = message.text
    return reply
