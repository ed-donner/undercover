"""The queue agent: works the queue in one run, handing each claim to a claim agent."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage

from agent import api, main
from agent.main import describe, model
from agent.middleware import MissedClaimsCheck
from agent.queue_tools import queue_tools

RECURSION_LIMIT = 1000
STALE_CLAIM = "The run stopped while working this claim"


def recover_stale_claims() -> None:
    """Put back in the queue any claim an earlier run left in progress."""
    for claim in api.get("/api/claims"):
        if claim["status"] == "in_progress":
            api.post(f"/api/claims/{claim['claim_id']}/failure", {"error": STALE_CLAIM})


def show(message: AnyMessage) -> None:
    """Print one message of the queue agent's work."""
    if isinstance(message, HumanMessage):
        print(f"check: {message.text}")
    for kind, text in describe(message):
        print(f"{kind}: {text}")


def work_queue(cap: int, llm: BaseChatModel | None = None) -> str:
    """Work up to `cap` waiting claims in one run and return the run's summary."""
    run_id = api.post("/api/runs", {"cap": cap})["run_id"]
    recover_stale_claims()
    agent = create_agent(
        llm or model(),
        tools=queue_tools(run_id),
        system_prompt=api.get("/api/instructions")["queue"],
        middleware=[
            ModelRetryMiddleware(
                max_retries=main.RETRIES,
                initial_delay=main.RETRY_DELAY,
                on_failure="error",
            ),
            MissedClaimsCheck(run_id),
        ],
    )
    summary = ""
    for chunk in agent.stream(
        {
            "messages": [
                {
                    "role": "user",
                    "content": f"Work the queue. Your cap is {cap} claims.",
                }
            ]
        },
        config={"recursion_limit": RECURSION_LIMIT},
        stream_mode="updates",
    ):
        for update in chunk.values():
            for message in (update or {}).get("messages", []):
                show(message)
                if isinstance(message, AIMessage):
                    summary = message.text
    api.post(f"/api/runs/{run_id}/finish", {"summary": summary})
    return summary
