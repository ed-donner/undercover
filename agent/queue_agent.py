"""The queue agent: plans a run, hands each claim to a fresh claim agent, sums up.

What must happen every time is code around the model: the cap, ticking the
to-do list, the claim agents running in parallel, and the check for missed
claims. The model chooses the order, writes the plan and writes the summary.
"""

import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    hook_config,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime
from pydantic import BaseModel

from agent import claim_agent, main
from agent.claim_agent import Report

PARALLEL_CLAIMS = 5
CALL_LIMIT = 50
NUDGES = 2
LONGEST_ERROR = 300

TodoStatus = Literal["to_do", "in_progress", "done", "for_handler"]

# The to-do status for a claim, from the claim's state after its claim agent.
TICKS: dict[str, TodoStatus] = {
    "decided": "done",
    "awaiting_signoff": "done",
    "needs_handler": "for_handler",
    "waiting": "to_do",
}


class TodoItem(BaseModel):
    """One item on the to-do list."""

    task: str
    status: TodoStatus
    claim_id: str | None = None


@dataclass
class Run:
    """One run of the queue: what the harness tracks while the queue agent works."""

    client: httpx.Client
    run_id: str
    cap: int
    claim_model: Callable[[str], BaseChatModel] | None = None
    on_report: Callable[[Report], None] = lambda _: None
    todos: list[dict[str, Any]] = field(default_factory=list)
    ticks: dict[str, TodoStatus] = field(default_factory=dict)
    tried: set[str] = field(default_factory=set)
    reports: list[Report] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def save_todos(self) -> None:
        """Save the to-do list, with the harness's own status for every claim worked.

        The harness's ticks win over the model's, so a stale rewrite of the list
        by the model can never undo them.
        """
        with self.lock:
            listed = {item["claim_id"] for item in self.todos}
            self.todos += [
                {"task": f"Decide {claim_id}", "status": status, "claim_id": claim_id}
                for claim_id, status in self.ticks.items()
                if claim_id not in listed
            ]
            for item in self.todos:
                item["status"] = self.ticks.get(item["claim_id"], item["status"])
            self.client.put(
                f"/api/runs/{self.run_id}/todos", json={"todos": self.todos}
            ).raise_for_status()

    def tick(self, claim_id: str, status: TodoStatus | None) -> None:
        """Set a claim's to-do status, or clear it if the claim was never started."""
        with self.lock:
            if status is None:
                self.ticks.pop(claim_id, None)
            else:
                self.ticks[claim_id] = status
        self.save_todos()

    def waiting(self) -> list[dict[str, Any]]:
        """Return the waiting claims, oldest submitted first."""
        claims = self.client.get("/api/claims").raise_for_status().json()
        waiting = [c for c in claims if c["status"] == "waiting"]
        return sorted(waiting, key=lambda c: (c["submitted_on"], c["claim_id"]))

    def missed(self) -> list[str]:
        """Return the waiting claims the run should still work.

        Those it tried once that are back in the queue, and, while the run is
        under its cap, the oldest of the others.
        """
        waiting = [c["claim_id"] for c in self.waiting()]
        retries = [c for c in waiting if c in self.tried]
        room = self.cap - len(self.tried)
        return retries + [c for c in waiting if c not in self.tried][: max(room, 0)]

    def work_one(self, claim_id: str) -> Report:
        """Hand one claim to a fresh claim agent and tick the to-do list."""
        before: TodoStatus | None = self.ticks.get(claim_id)
        self.tick(claim_id, "in_progress")
        try:
            report = claim_agent.run_claim(
                claim_id,
                uuid.uuid4().hex,
                self.claim_model(claim_id) if self.claim_model else None,
            )
        except Exception as error:  # noqa: BLE001 - one claim never stops the run
            report = Report(
                claim_id, f"{claim_id}: failed ({str(error)[:LONGEST_ERROR]})"
            )
        self.tick(claim_id, TICKS.get(report.status) or before)
        with self.lock:
            if not report.status and before is None:
                self.tried.discard(claim_id)
            self.reports.append(report)
        self.on_report(report)
        return report

    def work_claims(self, claim_ids: list[str]) -> str:
        """Work claims in parallel, up to the cap, and return a line for each."""
        lines: dict[str, str] = {}
        accepted: list[str] = []
        for claim_id in dict.fromkeys(claim_ids):
            if claim_id not in self.tried and len(self.tried) >= self.cap:
                lines[claim_id] = (
                    f"{claim_id}: refused, the run has reached its cap of"
                    f" {self.cap} claims"
                )
                continue
            self.tried.add(claim_id)
            accepted.append(claim_id)
        with ThreadPoolExecutor(PARALLEL_CLAIMS) as pool:
            for report in pool.map(self.work_one, accepted):
                lines[report.claim_id] = report.line
        return "\n".join(lines[claim_id] for claim_id in dict.fromkeys(claim_ids))

    def tools(self) -> list[BaseTool]:
        """Build the queue agent's tools, which act only through the harness."""

        @tool
        def list_waiting_claims() -> str:
            """List the claims waiting in the queue, oldest submitted first."""
            waiting = self.waiting()
            header = (
                f"{len(waiting)} claims are waiting. This run has worked"
                f" {len(self.tried)} of its cap of {self.cap} claims."
            )
            rows = [
                f"{c['claim_id']} | {c['claim_type']}"
                f" | {main.money(c['amount_claimed'])} | submitted {c['submitted_on']}"
                f"{' | failed once' if c['failures'] else ''} | {c['summary']}"
                for c in waiting
            ]
            return "\n".join([header, *rows])

        @tool
        def write_todos(todos: list[TodoItem]) -> str:
            """Write your to-do list for this run, replacing the last one you wrote."""
            with self.lock:
                self.todos = [todo.model_dump() for todo in todos]
            self.save_todos()
            return f"Saved the to-do list with {len(todos)} items."

        @tool
        def work_claims(claim_ids: list[str]) -> str:
            """Hand claims to claim agents to decide; you get a line back for each."""
            return self.work_claims(claim_ids)

        return [list_waiting_claims, write_todos, work_claims]


class MissedClaimsCheck(AgentMiddleware[Any, Any]):
    """Send the queue agent back to work when it tries to finish with claims missed."""

    def __init__(self, run: Run) -> None:
        super().__init__()
        self.run = run
        self.nudges = 0

    @hook_config(can_jump_to=["model"])
    def after_model(
        self, state: AgentState[Any], runtime: Runtime[Any]
    ) -> dict[str, Any] | None:
        """When the model finishes without calling a tool, check for missed claims."""
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or last.tool_calls or self.nudges >= NUDGES:
            return None
        missed = self.run.missed()
        if not missed:
            return None
        self.nudges += 1
        reminder = (
            f"Before you finish: {', '.join(missed)} are still waiting and this run"
            " should work them. Hand them to work_claims, then finish."
        )
        return {"messages": [HumanMessage(reminder)], "jump_to": "model"}


@dataclass
class Outcome:
    """How a run of the queue went."""

    status: Literal["finished", "failed"]
    summary: str
    reports: list[Report]
    model_calls: int = 0
    tokens: int = 0


def run_queue(
    cap: int,
    queue_model: BaseChatModel | None = None,
    claim_model: Callable[[str], BaseChatModel] | None = None,
    on_report: Callable[[Report], None] = lambda _: None,
) -> Outcome:
    """Record a run capped at `cap` claims, then work it."""
    with main.backend() as client:
        started = client.post("/api/runs", json={"cap": cap}).raise_for_status()
    return work_queue(
        started.json()["run_id"], cap, queue_model, claim_model, on_report
    )


def work_queue(
    run_id: str,
    cap: int,
    queue_model: BaseChatModel | None = None,
    claim_model: Callable[[str], BaseChatModel] | None = None,
    on_report: Callable[[Report], None] = lambda _: None,
) -> Outcome:
    """Run the queue agent on a recorded run, then record its summary."""
    with main.backend() as client:
        run = Run(client, run_id, cap, claim_model, on_report)
        instructions = client.get("/api/instructions").raise_for_status().json()
        middleware: list[AgentMiddleware[Any, Any]] = [
            ModelRetryMiddleware(
                max_retries=claim_agent.RETRIES,
                on_failure="error",
                initial_delay=claim_agent.RETRY_DELAY_SECONDS,
            ),
            ModelCallLimitMiddleware(run_limit=CALL_LIMIT, exit_behavior="error"),
            MissedClaimsCheck(run),
        ]
        agent = create_agent(
            queue_model or main.model(),
            tools=run.tools(),
            system_prompt=instructions["queue"],
            middleware=middleware,
        )
        request = f"Run the queue. This run's cap is {cap} claims."
        outcome = Outcome("finished", "", run.reports)
        try:
            result = agent.invoke({"messages": [{"role": "user", "content": request}]})
            replies = [m for m in result["messages"] if isinstance(m, AIMessage)]
            outcome.summary = str(replies[-1].text)
            outcome.model_calls = len(replies)
            outcome.tokens = sum(
                (m.usage_metadata or {}).get("total_tokens", 0) for m in replies
            )
        except Exception as error:  # noqa: BLE001 - the run is recorded as failed
            outcome.status = "failed"
            outcome.summary = f"The run failed: {str(error)[:LONGEST_ERROR]}"
        client.post(
            f"/api/runs/{run.run_id}/finish",
            json={"status": outcome.status, "summary": outcome.summary},
        ).raise_for_status()
    return outcome
