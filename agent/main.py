"""The UnderCover Agent."""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import SecretStr

from agent import api
from agent.tools import TOOLS

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
RESULT_PREVIEW = 300
NO_DECISION = {
    "decision": "refer",
    "payout": 0,
    "reason": "The agent did not reach a decision.",
    "policy_section": "None",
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


def describe(message: AnyMessage) -> list[tuple[str, str]]:
    """Turn one message into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [("tool_result", f"{message.name}: {message.text[:RESULT_PREVIEW]}")]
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
    if api.get(f"/api/claims/{claim_id}")["status"] == "in_progress":
        api.post(f"/api/claims/{claim_id}/decision", NO_DECISION)
    return reply
