"""The tools of the claim agent, which works one claim, and of the queue agent.

Each tool is a call to the backend's API. What a tool needs to know about the claim or
the run it serves comes from the agent's context, through its ToolRuntime.
"""

import threading
from _thread import LockType
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from langchain.tools import ToolRuntime, tool
from langchain_core.tools import ToolException

from agent import api
from agent.api import Document, Json, Todo

WAITING_FIELDS = [
    "claim_id",
    "claim_type",
    "summary",
    "amount_claimed",
    "submitted_on",
    "failures",
]


@dataclass
class ClaimContext:
    """The claim a claim agent is working."""

    claim_id: str


@dataclass
class RunContext:
    """One run over the queue: its cap, how to work a claim, and the claims started."""

    run_id: int
    max_claims: int
    work: Callable[[str], str]
    started: set[str] = field(default_factory=set)
    lock: LockType = field(default_factory=threading.Lock)


@tool
def get_claim(runtime: ToolRuntime[ClaimContext]) -> Json:
    """Get the claim in full: the customer's story, the items and the documents."""
    return api.get_claim(runtime.context.claim_id)


@tool
def get_policy(policy_id: str) -> Json:
    """Get a policy: its plan, add-ons, purchase date, trip and travelers."""
    return api.get_policy(policy_id)


@tool
def get_claim_history(customer_id: str) -> Json:
    """Get a customer's earlier claims."""
    return api.get_claim_history(customer_id)


@tool
def get_contents(document: Document) -> Json:
    """List the sections of the wording or the manual, with the topics in each."""
    return api.get_contents(document)


@tool
def read_section(
    document: Document, section: int, runtime: ToolRuntime[ClaimContext]
) -> Json:
    """Read one section of the policy wording or the claims manual."""
    return api.read_section(runtime.context.claim_id, document, section)


@tool
def decide_claim(
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
    runtime: ToolRuntime[ClaimContext],
) -> Json:
    """Record the decision on the claim, and get the claim back with its new status."""
    return api.decide_claim(
        runtime.context.claim_id,
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(amount: float, runtime: ToolRuntime[ClaimContext]) -> Json:
    """Pay the approved claim its payout in US dollars."""
    return api.pay_claim(runtime.context.claim_id, amount)


@tool
def list_waiting_claims() -> list[Json]:
    """List the waiting claims, with what each is about and its failures so far."""
    return [
        {key: claim[key] for key in WAITING_FIELDS} for claim in api.waiting_claims()
    ]


@tool
def write_todos(todos: list[Todo], runtime: ToolRuntime[RunContext]) -> str:
    """Replace your to-do list for this run with these items and statuses."""
    api.update_todos(runtime.context.run_id, todos)
    return "To-do list saved."


@tool
def work_claim(claim_id: str, runtime: ToolRuntime[RunContext]) -> str:
    """Hand a waiting claim to a fresh claim agent, and get back how it ended."""
    run = runtime.context
    with run.lock:  # claims handed over together are worked one at a time
        if claim_id not in run.started and len(run.started) >= run.max_claims:
            raise ToolException(
                f"{claim_id} stays waiting: this run has reached its cap"
                f" of {run.max_claims} claims."
            )
        line = run.work(claim_id)
        run.started.add(claim_id)
        return line


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    get_contents,
    read_section,
    decide_claim,
    pay_claim,
]
QUEUE_TOOLS = [list_waiting_claims, write_todos, work_claim]
