"""The queue agent: one run over the waiting claims, with a fresh claim agent each."""

import json
import threading
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime

from agent import main
from agent.tools import api

RUN_STEP_LIMIT = 500
REMINDERS = 2
FIELDS = ["claim_id", "claim_type", "summary", "amount_claimed", "submitted_on"]


class Todo(TypedDict):
    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


def waiting() -> list[dict[str, Any]]:
    """Return the waiting claims, in queue order."""
    claims = api("GET", "/api/claims").raise_for_status().json()
    return [claim for claim in claims if claim["status"] == "waiting"]


@dataclass
class Run:
    """One run over the queue: its cap, and the claims it has started."""

    run_id: int
    max_claims: int
    tried: set[str] = field(default_factory=set)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def work(self, claim_id: str) -> str:
        """Work one claim within the cap, one claim at a time."""
        with self.lock:
            if claim_id not in self.tried and len(self.tried) >= self.max_claims:
                return (
                    f"{claim_id}  {main.NOT_STARTED}: this run has reached its cap"
                    f" of {self.max_claims} claims, so the claim stays waiting"
                )
            line = main.work(claim_id)
            if main.NOT_STARTED not in line:
                self.tried.add(claim_id)
            return line

    def reminder(self) -> str | None:
        """Name the waiting claims the run should still work, if there are any."""
        ids = [claim["claim_id"] for claim in waiting()]
        retries = [claim_id for claim_id in ids if claim_id in self.tried]
        room = self.max_claims - len(self.tried)
        untried = [claim_id for claim_id in ids if claim_id not in self.tried][:room]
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
        parts.append(
            "Work them, keep your to-do list up to date, then write the summary."
        )
        return " ".join(parts)


class CheckMissedClaims(AgentMiddleware):
    """Send the queue agent back to work when it tries to finish with claims missed."""

    def __init__(self, run: Run) -> None:
        super().__init__()
        self.run = run
        self.reminders = 0

    @hook_config(can_jump_to=["model"])
    def after_model(
        self, state: AgentState, runtime: Runtime[None]
    ) -> dict[str, Any] | None:
        """When the agent answers without a tool call, check for missed claims."""
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        if self.reminders >= REMINDERS:
            return None
        reminder = self.run.reminder()
        if reminder is None:
            return None
        self.reminders += 1
        return {"messages": [HumanMessage(reminder)], "jump_to": "model"}


def queue_tools(run: Run) -> list[BaseTool]:
    """The queue agent's tools, for this run."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims, with what each is about and its failures so far."""
        return json.dumps(
            [{key: claim[key] for key in [*FIELDS, "failures"]} for claim in waiting()]
        )

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Replace your to-do list for this run with these items and statuses."""
        response = api("PUT", f"/api/runs/{run.run_id}/todos", {"todos": todos})
        return "To-do list saved." if response.is_success else response.text

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand a waiting claim to a fresh claim agent, and get back how it ended."""
        return run.work(claim_id)

    return [list_waiting_claims, write_todos, work_claim]


def run_queue(max_claims: int, llm: BaseChatModel | None = None) -> str:
    """Work the queue in one run of up to max_claims claims, and return its summary."""
    instructions = api("GET", "/api/instructions").raise_for_status().json()["queue"]
    started = api("POST", "/api/runs", {"max_claims": max_claims})
    run = Run(started.raise_for_status().json()["run_id"], max_claims)
    agent = create_agent(
        llm or main.model(),
        tools=queue_tools(run),
        system_prompt=instructions,
        middleware=[main.model_retry(), CheckMissedClaims(run)],
    )
    request = f"Work the queue. This run may work up to {max_claims} claims."
    summary = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": request}]},
        config={"recursion_limit": RUN_STEP_LIMIT},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in (node or {}).get("messages", []):
                if isinstance(message, ToolMessage) and message.name == "work_claim":
                    print(message.text, flush=True)
                elif isinstance(message, AIMessage) and not message.tool_calls:
                    summary = message.text
    finished = api("POST", f"/api/runs/{run.run_id}/finish", {"summary": summary})
    finished.raise_for_status()
    return summary
