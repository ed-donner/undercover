"""The queue agent's check that it has not missed a waiting claim within its cap."""

from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.runtime import Runtime

from agent import api

MAX_NUDGES = 3


class MissedClaimsCheck(AgentMiddleware):
    """When the agent tries to finish, send it back to any claims it has missed."""

    def __init__(self, run_id: int) -> None:
        super().__init__()
        self.run_id = run_id
        self.nudges = 0

    @hook_config(can_jump_to=["model"])
    def after_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        """Name the missed claims and jump back to the model, at most three times."""
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        missed = api.get(f"/api/runs/{self.run_id}/remaining")
        if not missed or self.nudges >= MAX_NUDGES:
            return None
        self.nudges += 1
        ids = ", ".join(claim["claim_id"] for claim in missed)
        reminder = (
            "Before you finish: these waiting claims are still within your cap"
            f" and have not been worked to a decision: {ids}. Work them, then finish."
        )
        return {"messages": [HumanMessage(content=reminder)], "jump_to": "model"}
