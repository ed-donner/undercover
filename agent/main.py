"""Public entry points for the UnderCover Agent."""

from uuid import uuid4

from langchain_core.language_models import BaseChatModel

import agent.client as client_mod
from agent.claim_worker import run_claim
from agent.client import backend, model


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the claim handler on one claim and return a one-line summary."""
    return run_claim(claim_id, thread_id, llm=llm)


def waiting_claim_ids() -> list[str]:
    """Return waiting claim IDs in queue order from the backend."""
    with client_mod.backend() as client:
        response = client.get("/api/claims")
    response.raise_for_status()
    return [c["claim_id"] for c in response.json() if c["status"] == "waiting"]


def run_cli(args: list[str], llm: BaseChatModel | None = None) -> list[str]:
    """Run one named claim or every waiting claim in queue order."""
    claim_ids = [args[0]] if args else waiting_claim_ids()
    outputs: list[str] = []
    for claim_id in claim_ids:
        summary = run(claim_id, f"{claim_id}-{uuid4().hex[:8]}", llm=llm)
        print(summary)
        outputs.append(summary)
    return outputs


__all__ = ["backend", "model", "run", "run_cli", "waiting_claim_ids"]
