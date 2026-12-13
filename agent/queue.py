"""The queue agent: one run works the queue through a fresh claim agent per claim."""

import uuid
from collections.abc import Callable
from typing import Any, Literal

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from agent.main import call, model, retry, run

MISSED_ROUNDS = 2
MAX_ATTEMPTS = 2

ClaimModel = Callable[[str], BaseChatModel]


class Todo(BaseModel):
    """One item on the to-do list."""

    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


def outcome(claim: dict[str, Any], reason: str) -> str:
    """Return the one line a claim agent reports back."""
    claim_id, state, decision = claim["claim_id"], claim["state"], claim["decision"]
    if decision:
        return (
            f"{claim_id}: {decision['decision']} ${decision['payout']:,.2f} ({state})"
        )
    where = "left for a handler" if state == "needs_handler" else "back in the queue"
    return f"{claim_id}: failed ({reason}), {where}"


class Run:
    """One run of the queue: its cap and the claims it has started."""

    def __init__(self, run_id: int, cap: int, claim_model: ClaimModel) -> None:
        self.run_id = run_id
        self.cap = cap
        self.claim_model = claim_model
        self.started: set[str] = set()

    def work(self, claim_id: str) -> str:
        """Work one claim with a fresh claim agent and return one line."""
        claim = call("GET", f"/api/claims/{claim_id}")
        if claim_id not in self.started and len(self.started) >= self.cap:
            return f"{claim_id}: not started, the run has reached its cap of {self.cap}"
        if claim["state"] != "waiting":
            return f"{claim_id}: not started, it is {claim['state']}"
        self.started.add(claim_id)
        reason = "finished without a decision"
        try:
            run(
                claim_id,
                f"{claim_id}-{uuid.uuid4().hex[:8]}",
                self.claim_model(claim_id),
            )
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"[:200]
        claim = call("GET", f"/api/claims/{claim_id}")
        if claim["state"] == "in_progress":
            call("POST", f"/api/claims/{claim_id}/release", {"reason": reason})
            claim = call("GET", f"/api/claims/{claim_id}")
        line = outcome(claim, reason)
        print(line)
        return line

    def missed(self) -> list[str]:
        """Return waiting claims this run should still work."""
        claims = call("GET", "/api/claims")
        waiting = [c["claim_id"] for c in claims if c["state"] == "waiting"]
        retries = [c for c in waiting if c in self.started]
        room = self.cap - len(self.started)
        return retries + [c for c in waiting if c not in self.started][:room]

    def tools(self) -> list[BaseTool]:
        """Return the queue agent's tools, bound to this run."""

        @tool
        def list_waiting_claims() -> Any:
            """List the waiting claims and how many more this run may start."""
            claims = call("GET", "/api/claims")
            return {
                "claims_left_under_cap": self.cap - len(self.started),
                "waiting": [
                    {k: c[k] for k in ("claim_id", "claim_type", "summary")}
                    for c in claims
                    if c["state"] == "waiting"
                ],
            }

        @tool
        def write_todos(todos: list[Todo]) -> str:
            """Replace the whole to-do list for this run."""
            body = {"todos": [todo.model_dump() for todo in todos]}
            call("POST", f"/api/runs/{self.run_id}/todos", body)
            return "Saved."

        @tool
        def work_claim(claim_id: str) -> str:
            """Hand one claim to a fresh claim agent and get its outcome in a line."""
            return self.work(claim_id)

        tools = [list_waiting_claims, write_todos, work_claim]
        for each_tool in tools:
            each_tool.handle_tool_error = True
        return tools


def run_queue(
    cap: int,
    llm: BaseChatModel | None = None,
    claim_model: ClaimModel | None = None,
) -> str:
    """Work up to `cap` waiting claims in one run and return the summary."""
    started = call("POST", "/api/runs", {"cap": cap})
    queue_run = Run(started["run_id"], cap, claim_model or (lambda _: model()))
    agent = create_agent(
        llm or model(),
        tools=queue_run.tools(),
        system_prompt=call("GET", "/api/instructions")["queue"],
        middleware=[retry()],
    )
    messages: list[Any] = [HumanMessage(f"Run the queue. Work at most {cap} claims.")]
    config: Any = {"recursion_limit": 20 * cap + 50}
    try:
        for round_number in range(1 + MISSED_ROUNDS):
            messages = agent.invoke({"messages": messages}, config)["messages"]
            missed = queue_run.missed()
            if not missed or round_number == MISSED_ROUNDS:
                break
            messages.append(
                HumanMessage(
                    f"These claims are still waiting within this run: "
                    f"{', '.join(missed)}. Work them, then write your summary."
                )
            )
        summary = messages[-1].text
    except Exception as error:
        summary = f"The run stopped early: {type(error).__name__}: {error}"
    call("POST", f"/api/runs/{started['run_id']}/finish", {"summary": summary})
    return summary


def work_one(claim_id: str, claim_model: ClaimModel | None = None) -> str:
    """Work one named claim, trying again once if it fails."""
    one = Run(0, 1, claim_model or (lambda _: model()))
    line = one.work(claim_id)
    for _ in range(MAX_ATTEMPTS - 1):
        if not line.endswith("back in the queue"):
            break
        line = one.work(claim_id)
    return line
