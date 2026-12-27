"""The UnderCover Agent."""

import json
import os
import uuid

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent.tools import TOOLS, api

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
NOT_STARTED = "not started"
RETRY_DELAY = 1.0
CLAIM_STEP_LIMIT = 50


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


def model_retry() -> ModelRetryMiddleware:
    """Retry a failed model call with backoff, then let the failure through."""
    return ModelRetryMiddleware(
        max_retries=3, on_failure="error", initial_delay=RETRY_DELAY
    )


def claim_middleware() -> list[AgentMiddleware]:
    """Retry the model, and the tools when they can't reach the backend."""
    return [
        model_retry(),
        ToolRetryMiddleware(
            max_retries=3,
            retry_on=(httpx.TransportError,),
            on_failure="error",
            initial_delay=RETRY_DELAY,
        ),
    ]


def steps(message: BaseMessage) -> list[tuple[str, str]]:
    """Turn one of the agent's messages into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [("tool_result", f"{message.name}: {message.text}")]
    found: list[tuple[str, str]] = [("message", message.text)] if message.text else []
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            args = ", ".join(
                f"{k}={json.dumps(v, ensure_ascii=False)}"
                for k, v in call["args"].items()
            )
            found.append(("tool_call", f"{call['name']}({args})"))
    return found


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim in progress to a decision, recording each step as it goes."""
    instructions = api("GET", "/api/instructions").raise_for_status().json()["claim"]
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=instructions,
        middleware=claim_middleware(),
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": CLAIM_STEP_LIMIT,
        },
        stream_mode="updates",
    ):
        for message in [m for node in update.values() for m in node["messages"]]:
            for kind, text in steps(message):
                step = {"kind": kind, "text": text}
                api("POST", f"/api/claims/{claim_id}/steps", step).raise_for_status()
            reply = message.text
    return reply


def report(claim: dict) -> str:
    """Say in one line how a claim stands."""
    decision = claim["decision"]
    outcome = (
        f"{decision['decision']}  ${decision['payout']:,.2f}"
        if decision
        else "no decision"
    )
    paid = "  paid" if claim["payment"] else ""
    return f"{claim['claim_id']}  {outcome}  {claim['status']}{paid}"


def work(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one waiting claim, put it back if it fails, and say how it ended."""
    started = api("POST", f"/api/claims/{claim_id}/start")
    if started.is_error:
        return f"{claim_id}  {NOT_STARTED}: {started.json()['detail']}"
    try:
        run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}", llm)
        problem = "The agent finished without recording a decision."
    except Exception as error:  # any failure puts the claim back, so the run goes on
        problem = f"{type(error).__name__}: {error}".splitlines()[0]
    claim = api("GET", f"/api/claims/{claim_id}").raise_for_status().json()
    if claim["status"] != "in_progress":
        return report(claim)
    released = api("POST", f"/api/claims/{claim_id}/release", {"reason": problem})
    return (
        f"{claim_id}  failed: {problem}  {released.raise_for_status().json()['status']}"
    )
