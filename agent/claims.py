"""UnderCover's claims work: one claim with a claim agent, or a run over the queue."""

import json
import uuid

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from agent import api, harness
from agent.api import Json
from agent.tools import CLAIM_TOOLS, QUEUE_TOOLS, ClaimContext, RunContext

CLAIM_STEP_LIMIT = 50
RUN_STEP_LIMIT = 500
REMINDERS = 2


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


def run_claim_agent(
    claim_id: str, thread_id: str, llm: BaseChatModel | None = None
) -> None:
    """Work one claim in progress to a decision, recording each step on the claim."""
    agent = harness.build_agent(
        api.get_instructions()["claim"], CLAIM_TOOLS, ClaimContext, llm=llm
    )

    def record(message: BaseMessage) -> None:
        for kind, text in steps(message):
            api.add_step(claim_id, kind, text)

    harness.run_agent(
        agent,
        f"Work claim {claim_id}.",
        ClaimContext(claim_id),
        {"recursion_limit": CLAIM_STEP_LIMIT, "configurable": {"thread_id": thread_id}},
        record,
    )


def report(claim: Json) -> str:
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
    """Work a waiting claim, put it back if that fails, and say how it ended.

    Raises api.ApiError, before any work, when the claim can't be started.
    """
    api.start_claim(claim_id)
    try:
        run_claim_agent(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}", llm)
        problem = "The agent finished without recording a decision."
    except Exception as error:  # any failure puts the claim back, so the run goes on
        problem = f"{type(error).__name__}: {error}".splitlines()[0]
    claim = api.get_claim(claim_id)
    if claim["status"] != "in_progress":
        return report(claim)
    released = api.release_claim(claim_id, problem)
    return f"{claim_id}  failed: {problem}  {released['status']}"


def missed_claims(run: RunContext) -> str | None:
    """Name the waiting claims the run should still work, if there are any."""
    waiting = [claim["claim_id"] for claim in api.waiting_claims()]
    retries = [claim_id for claim_id in waiting if claim_id in run.started]
    room = run.max_claims - len(run.started)
    untried = [claim_id for claim_id in waiting if claim_id not in run.started][:room]
    if not retries and not untried:
        return None
    parts = ["Before you finish:"]
    if retries:
        parts.append(
            f"these claims went back in the queue and need another try:"
            f" {', '.join(retries)}."
        )
    if untried:
        parts.append(
            f"the run has room for {room} more claims, and these are waiting:"
            f" {', '.join(untried)}."
        )
    parts.append("Work them, keep your to-do list up to date, then write the summary.")
    return " ".join(parts)


def print_outcome(message: BaseMessage) -> None:
    """Print each claim's line as the queue agent gets it back."""
    if isinstance(message, ToolMessage) and message.name == "work_claim":
        print(message.text, flush=True)


def run_queue(max_claims: int, llm: BaseChatModel | None = None) -> str:
    """Work the queue in one run of up to max_claims claims, and return its summary."""
    instructions = api.get_instructions()["queue"]
    run = RunContext(api.start_run(max_claims)["run_id"], max_claims, work)
    agent = harness.build_agent(
        instructions,
        QUEUE_TOOLS,
        RunContext,
        [harness.CheckBeforeFinishing(missed_claims, REMINDERS)],
        llm,
    )
    summary = harness.run_agent(
        agent,
        f"Work the queue. This run may work up to {max_claims} claims.",
        run,
        {"recursion_limit": RUN_STEP_LIMIT},
        print_outcome,
    )
    api.finish_run(run.run_id, summary)
    return summary
