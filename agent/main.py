"""Public entry points for the UnderCover Agent."""

import argparse
from typing import Any

from langchain_core.language_models import BaseChatModel

import agent.client as client_mod
from agent.claim_worker import run_claim
from agent.client import backend, model
from agent.queue_agent import run_queue


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the claim handler on one claim and return a one-line summary."""
    return run_claim(claim_id, thread_id, llm=llm)


def waiting_claim_ids() -> list[str]:
    """Return waiting claim IDs in queue order from the backend."""
    with client_mod.backend() as client:
        response = client.get("/api/claims")
    response.raise_for_status()
    return [c["claim_id"] for c in response.json() if c["status"] == "waiting"]


def parse_args(args: list[str]) -> argparse.Namespace:
    """Parse CLI arguments for `uv run -m agent`."""
    parser = argparse.ArgumentParser(
        prog="uv run -m agent",
        description="Run the UnderCover queue agent over waiting claims.",
    )
    parser.add_argument(
        "claim_id",
        nargs="?",
        default="",
        help="Optional claim ID to process a single claim.",
    )
    parser.add_argument(
        "--cap",
        type=int,
        default=0,
        help="Maximum number of waiting claims to process in this run.",
    )
    return parser.parse_args(args)


def run_cli(
    args: list[str],
    llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> dict[str, Any]:
    """Run one named claim or the waiting queue via the queue coordinator."""
    parsed = parse_args(args)
    result = run_queue(
        cap=parsed.cap,
        target_claim_id=parsed.claim_id,
        llm=llm,
        claim_llm=claim_llm,
    )
    print(result.get("summary", ""))
    return result


__all__ = [
    "backend",
    "model",
    "parse_args",
    "run",
    "run_cli",
    "run_queue",
    "waiting_claim_ids",
]
