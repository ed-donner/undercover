"""The queue agent's tools, built for one run."""

from typing import Literal, TypedDict

from langchain_core.tools import BaseTool, tool

from agent import api
from agent.attempt import attempt_claim


class Todo(TypedDict):
    """One item on the run's to-do list."""

    claim_id: str
    text: str
    status: Literal["to_do", "in_progress", "done", "handler"]


def waiting_claim_lines() -> str:
    """Describe each waiting claim in one line, in queue order."""
    return "\n".join(
        f"{c['claim_id']} | {c['claim_type']} | {c['summary']}"
        f" | ${c['amount_claimed']:,.2f} | submitted {c['submitted_on']}"
        for c in api.get("/api/claims")
        if c["status"] == "waiting"
    )


def queue_tools(run_id: int) -> list[BaseTool]:
    """Return the tools the queue agent uses on one run."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims in queue order: id, type, summary, amount, date."""
        return waiting_claim_lines() or "No claims are waiting."

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Replace the run's to-do list, which the claims team watches."""
        refusal = api.post_or_refusal(f"/api/runs/{run_id}/todos", {"todos": todos})
        return refusal or "The to-do list is saved."

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand one claim to a claim agent and get back its result in one line."""
        return attempt_claim(claim_id, run_id)

    return [list_waiting_claims, write_todos, work_claim]
