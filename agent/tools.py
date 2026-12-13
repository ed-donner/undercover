"""The agents' tools: the claim agent's and the queue agent's, with their contexts."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel

from agent import api

Document = Literal["policy-wording", "claims-manual"]


@dataclass
class ClaimContext:
    """What the claim agent's harness knows: the claim it is working."""

    claim_id: str


@dataclass
class RunContext:
    """What the queue agent's harness knows about the run."""

    run_id: int
    cap: int
    work_claim: Callable[["RunContext", str], str]
    started: set[str] = field(default_factory=set)
    reminders: int = 0


class Todo(BaseModel):
    """One item on the to-do list."""

    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


@tool
def get_claim(claim_id: str) -> Any:
    """Get a claim: the story, items, documents and amount claimed."""
    return api.get_claim(claim_id)


@tool
def get_policy(policy_id: str) -> Any:
    """Get a policy: plan, add-ons, trip dates and travelers."""
    return api.get_policy(policy_id)


@tool
def get_plan(plan: str) -> Any:
    """Get a plan's limits, waiting periods and deductible."""
    return api.get_plan(plan)


@tool
def get_customer(customer_id: str) -> Any:
    """Get a customer and their claim history."""
    return api.get_customer(customer_id)


@tool
def list_sections(document: Document) -> Any:
    """List the numbered sections of the policy wording or the claims manual."""
    return api.list_sections(document)


@tool
def read_section(document: Document, section: str) -> str:
    """Read one section, by its number, of the policy wording or claims manual."""
    found = api.get_section(document, section)
    return (
        f"{found['document']}, {found['number']}. {found['title']}\n\n{found['text']}"
    )


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    explanation: str,
    policy_section: str,
) -> Any:
    """Record the decision, with the payout in dollars and the reasons."""
    return api.record_decision(
        claim_id,
        {
            "decision": decision,
            "payout": payout,
            "explanation": explanation,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(claim_id: str, amount: float) -> Any:
    """Pay the approved payout in dollars. Refused until any needed sign-off."""
    return api.pay_claim(claim_id, amount)


@tool
def list_waiting_claims(runtime: ToolRuntime[RunContext]) -> Any:
    """List the waiting claims and how many more this run may start."""
    run = runtime.context
    return {
        "claims_left_under_cap": run.cap - len(run.started),
        "waiting": [
            {key: claim[key] for key in ("claim_id", "claim_type", "summary")}
            for claim in api.list_claims()
            if claim["state"] == "waiting"
        ],
    }


@tool
def write_todos(todos: list[Todo], runtime: ToolRuntime[RunContext]) -> str:
    """Replace the whole to-do list for this run."""
    api.update_todos(runtime.context.run_id, [todo.model_dump() for todo in todos])
    return "Saved."


@tool
def work_claim(claim_id: str, runtime: ToolRuntime[RunContext]) -> str:
    """Hand one claim to a fresh claim agent and get its outcome in one line."""
    return runtime.context.work_claim(runtime.context, claim_id)


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_plan,
    get_customer,
    list_sections,
    read_section,
    record_decision,
    pay_claim,
]
QUEUE_TOOLS = [list_waiting_claims, write_todos, work_claim]
