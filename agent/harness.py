"""The harness: the model, the middleware and the two agents that run on them."""

import os
import uuid
from collections.abc import Callable
from typing import Any

from dotenv import load_dotenv
from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    after_agent,
    wrap_tool_call,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.runtime import Runtime
from pydantic import SecretStr

from agent import api, claims
from agent.tools import CLAIM_TOOLS, QUEUE_TOOLS, ClaimContext, RunContext

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT = 120
RETRY_DELAY = 2.0
CLAIM_MODEL_CALLS = 30
MAX_REMINDERS = 2

ClaimModel = Callable[[str], BaseChatModel]
Middleware = AgentMiddleware[Any, Any, Any]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
    )


def retry() -> Middleware:
    """Retry failed model calls with backoff, then raise."""
    return ModelRetryMiddleware(
        max_retries=2, initial_delay=RETRY_DELAY, on_failure="error"
    )


@wrap_tool_call
def errors_to_model(request: Any, handler: Callable[[Any], Any]) -> Any:
    """Return a backend error to the model as the tool's result."""
    try:
        return handler(request)
    except api.ApiError as error:
        return ToolMessage(
            str(error), tool_call_id=request.tool_call["id"], status="error"
        )


@wrap_tool_call
def record_steps(request: Any, handler: Callable[[Any], Any]) -> Any:
    """Post each tool call, and each section read, to the claim as a step."""
    claim_id = request.runtime.context.claim_id
    name, args = request.tool_call["name"], request.tool_call["args"]
    if name != "read_section":
        api.record_step(claim_id, "tool", f"{name} {args}")
    result = handler(request)
    if name == "read_section":
        read = result.status != "error"
        heading = str(result.content).splitlines()[0]
        api.record_step(claim_id, "read" if read else "tool", heading)
    return result


@after_agent(can_jump_to=["model"])
def check_for_missed_claims(
    state: AgentState[Any], runtime: Runtime[RunContext]
) -> dict[str, Any] | None:
    """Send the queue agent back to claims still waiting within the run."""
    run = runtime.context
    missed = claims.still_to_work(run.started, run.cap)
    if not missed or run.reminders >= MAX_REMINDERS:
        return None
    run.reminders += 1
    reminder = (
        f"These claims are still waiting within this run: {', '.join(missed)}. "
        "Work them, then write your summary."
    )
    return {"messages": [HumanMessage(reminder)], "jump_to": "model"}


def run_claim(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the claim agent on one claim and return its final reply."""
    api.start_claim(claim_id)
    middleware: list[Middleware] = [
        retry(),
        ModelCallLimitMiddleware(run_limit=CLAIM_MODEL_CALLS, exit_behavior="error"),
        record_steps,
        errors_to_model,
    ]
    agent = create_agent(
        llm or model(),
        tools=CLAIM_TOOLS,
        system_prompt=api.get_instructions()["claim"],
        middleware=middleware,
        context_schema=ClaimContext,
    )
    result = agent.invoke(
        {"messages": [HumanMessage(f"Work claim {claim_id}.")]},
        {"configurable": {"thread_id": thread_id}},
        context=ClaimContext(claim_id),
    )
    reply = result["messages"][-1].text
    api.record_step(claim_id, "reply", reply)
    return reply


def claim_worker(claim_model: ClaimModel) -> Callable[[RunContext, str], str]:
    """Return how a run works one claim: a fresh claim agent, released on failure."""

    def work_claim(run: RunContext, claim_id: str) -> str:
        state = api.get_claim(claim_id)["state"]
        if claim_id not in run.started and len(run.started) >= run.cap:
            return f"{claim_id}: not started, the run has reached its cap of {run.cap}"
        if state != "waiting":
            return f"{claim_id}: not started, it is {state}"
        run.started.add(claim_id)
        reason = "finished without a decision"
        thread_id = f"{claim_id}-{uuid.uuid4().hex[:8]}"
        try:
            run_claim(claim_id, thread_id, claim_model(claim_id))
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"[:200]
        if api.get_claim(claim_id)["state"] == "in_progress":
            api.release_claim(claim_id, reason)
        line = claims.outcome(api.get_claim(claim_id), reason)
        print(line)
        return line

    return work_claim


def default_claim_model(claim_id: str) -> BaseChatModel:
    """Give every claim agent the default model."""
    return model()


def run_queue(
    cap: int, llm: BaseChatModel | None = None, claim_model: ClaimModel | None = None
) -> str:
    """Work up to `cap` waiting claims in one run and return the summary."""
    run = api.start_run(cap)
    context = RunContext(
        run["run_id"], cap, claim_worker(claim_model or default_claim_model)
    )
    middleware: list[Middleware] = [retry(), check_for_missed_claims, errors_to_model]
    agent = create_agent(
        llm or model(),
        tools=QUEUE_TOOLS,
        system_prompt=api.get_instructions()["queue"],
        middleware=middleware,
        context_schema=RunContext,
    )
    try:
        result = agent.invoke(
            {"messages": [HumanMessage(f"Run the queue, up to {cap} claims.")]},
            {"recursion_limit": 20 * cap + 50},
            context=context,
        )
        summary = result["messages"][-1].text
    except Exception as error:
        summary = f"The run stopped early: {type(error).__name__}: {error}"
    api.finish_run(run["run_id"], summary)
    return summary


def work_one(claim_id: str, claim_model: ClaimModel | None = None) -> str:
    """Work one named claim, trying again once if it fails."""
    one = RunContext(0, 1, claim_worker(claim_model or default_claim_model))
    line = one.work_claim(one, claim_id)
    if line.endswith("back in the queue"):
        line = one.work_claim(one, claim_id)
    return line
