"""Queue coordinator agent that plans, delegates, retries, and verifies claims."""

import json
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from pydantic import BaseModel

import agent.client as client_mod
from agent.claim_worker import run_claim
from agent.client import api_call, fetch_instructions, model

TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]
FINALIZED_STATUSES = ("decided", "waiting_for_sign_off", "left_for_handler")


class TodoEntry(BaseModel):
    """One to-do list item maintained by the queue agent."""

    claim_id: str
    title: str
    status: TodoStatus
    note: str


@dataclass
class RunContext:
    """Mutable state for the currently executing queue run."""

    run_id: str
    cap: int
    target_claim_id: str
    claim_llm: BaseChatModel | None
    worked_claims: set[str] = field(default_factory=set)


_run_context: ContextVar[RunContext | None] = ContextVar("run_context", default=None)


def _require_context() -> RunContext:
    ctx = _run_context.get()
    if ctx is None:
        raise RuntimeError("Queue run context is not initialized")
    return ctx


def _waiting_claims() -> list[dict[str, object]]:
    claims = api_call("GET", "/api/claims")
    if isinstance(claims, str):
        raise RuntimeError(claims)
    return [c for c in claims if c["status"] == "waiting"]


@tool
def list_waiting_claims() -> str:
    """List claims currently waiting in the queue with attempt counts."""
    ctx = _require_context()
    waiting = _waiting_claims()
    if ctx.target_claim_id:
        waiting = [c for c in waiting if c["claim_id"] == ctx.target_claim_id]
    summary = [
        {
            "claim_id": c["claim_id"],
            "claim_type": c["claim_type"],
            "summary": c["summary"],
            "amount_claimed": c["amount_claimed"],
            "attempts": c["attempts"],
        }
        for c in waiting
    ]
    return json.dumps(
        {
            "cap": ctx.cap,
            "worked_count": len(ctx.worked_claims),
            "waiting_claims": summary,
        },
        indent=2,
    )


@tool
def update_todos(todos: list[TodoEntry]) -> str:
    """Update the live to-do list shown on the dashboard for this run."""
    ctx = _require_context()
    payload = {"todos": [item.model_dump() for item in todos]}
    result = api_call("PUT", f"/api/runs/{ctx.run_id}/todos", payload)
    if isinstance(result, str):
        return result
    return f"Updated {len(todos)} to-do items on {ctx.run_id}."


@tool
def work_claim(claim_id: str) -> str:
    """Delegate one waiting claim to a fresh claim-handler helper."""
    ctx = _require_context()
    if ctx.target_claim_id and claim_id != ctx.target_claim_id:
        return f"Skipped {claim_id}: run is scoped to {ctx.target_claim_id}."
    current = api_call("GET", f"/api/claims/{claim_id}")
    if isinstance(current, str):
        return current
    if current["status"] != "waiting":
        return (
            f"Skipped {claim_id}: already {current['status']} "
            "(never decided or paid twice)."
        )
    if (
        ctx.cap > 0
        and claim_id not in ctx.worked_claims
        and len(ctx.worked_claims) >= ctx.cap
    ):
        return f"Skipped {claim_id}: cap of {ctx.cap} claims reached."

    ctx.worked_claims.add(claim_id)
    thread_id = f"{ctx.run_id}-{claim_id}-{uuid4().hex[:6]}"
    summary = run_claim(claim_id, thread_id, llm=ctx.claim_llm)
    print(summary)
    return summary


QUEUE_TOOLS = [list_waiting_claims, update_todos, work_claim]


def _sync_todo(run_id: str, claim_id: str, status: TodoStatus, note: str) -> None:
    run_data = api_call("GET", "/api/runs/current")
    if isinstance(run_data, str) or not run_data.get("run"):
        return
    todos = list(run_data["run"]["todos"])
    found = False
    cleaned: list[dict[str, str]] = []
    for item in todos:
        matches = item["claim_id"] == claim_id
        found = found or matches
        cleaned.append(
            {
                "claim_id": str(item["claim_id"]),
                "title": str(item["title"]),
                "status": str(status if matches else item["status"]),
                "note": str(note if matches else item["note"]),
            }
        )
    if not found:
        cleaned.append(
            {
                "claim_id": claim_id,
                "title": f"Work {claim_id}",
                "status": status,
                "note": note,
            }
        )
    api_call("PUT", f"/api/runs/{run_id}/todos", {"todos": cleaned})


def _sync_finalized_claim(run_id: str, claim: dict[str, object]) -> None:
    claim_id = str(claim["claim_id"])
    if claim["status"] == "left_for_handler":
        _sync_todo(
            run_id, claim_id, "left_for_handler", str(claim["failure_reason"] or "")
        )
        return
    payout = float(str(claim["payout"] or 0.0))
    _sync_todo(run_id, claim_id, "done", f"{claim['decision']} ${payout:,.2f}")


def _reconcile_scope(ctx: RunContext, target_ids: list[str]) -> list[str]:
    """Ensure every claim in scope is decided or left_for_handler (retrying once)."""
    summaries: list[str] = []
    for claim_id in target_ids:
        while True:
            claim = api_call("GET", f"/api/claims/{claim_id}")
            if isinstance(claim, str):
                break
            if claim["status"] in FINALIZED_STATUSES:
                _sync_finalized_claim(ctx.run_id, claim)
                break
            if claim["status"] != "waiting":
                break
            thread_id = f"{ctx.run_id}-{claim_id}-{uuid4().hex[:6]}"
            summary = run_claim(claim_id, thread_id, llm=ctx.claim_llm)
            print(summary)
            summaries.append(summary)
    return summaries


def _goal_prompt(cap: int, target_claim_id: str) -> str:
    if target_claim_id:
        return f"Process claim {target_claim_id} using your tools and report a summary."
    if cap > 0:
        return (
            f"Process up to {cap} waiting claims in queue order, keep your to-do list "
            "updated, verify no waiting claim within the cap was missed, and summarize."
        )
    return (
        "Process every waiting claim in the queue, keep your to-do list updated, "
        "verify no waiting claim was missed, and summarize."
    )


def run_queue(
    cap: int = 0,
    target_claim_id: str = "",
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> dict[str, Any]:
    """Run the queue coordinator once over waiting claims (or one named claim)."""
    initial_waiting = [str(c["claim_id"]) for c in _waiting_claims()]
    if target_claim_id:
        target_ids = [target_claim_id]
    elif cap > 0:
        target_ids = initial_waiting[:cap]
    else:
        target_ids = initial_waiting

    created = api_call(
        "POST", "/api/runs", {"cap": cap, "target_claim_id": target_claim_id}
    )
    if isinstance(created, str):
        raise RuntimeError(created)
    run_id = str(created["run_id"])
    instructions = str(fetch_instructions()["queue_instructions"])
    ctx = RunContext(
        run_id=run_id,
        cap=cap,
        target_claim_id=target_claim_id,
        claim_llm=claim_llm,
    )
    token = _run_context.set(ctx)
    reply = ""
    try:
        coordinator = create_agent(
            llm or model(),
            tools=QUEUE_TOOLS,
            system_prompt=instructions,
            middleware=[ModelRetryMiddleware(max_retries=3)],
        )
        result = coordinator.invoke(
            {
                "messages": [
                    {"role": "user", "content": _goal_prompt(cap, target_claim_id)}
                ]
            },
            config={"configurable": {"thread_id": run_id}},
        )
        reply = result["messages"][-1].text
    except Exception as exc:
        reply = f"Queue run encountered an error ({exc}); reconciled remaining claims."
    finally:
        extra = _reconcile_scope(ctx, target_ids)
        if extra and not reply:
            reply = "; ".join(extra)
        with client_mod.backend() as client:
            finished = client.post(
                f"/api/runs/{run_id}/finish",
                json={"summary": reply or "Completed queue run."},
            )
            finished.raise_for_status()
            run_result = finished.json()
        _run_context.reset(token)
    return dict(run_result)
