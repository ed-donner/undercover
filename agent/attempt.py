"""One try at a claim: a failure never leaves the claim stuck in progress."""

import uuid

from langchain_core.language_models import BaseChatModel

from agent import api
from agent.main import run

ERROR_LENGTH = 200


def outcome(claim: dict) -> str:
    """Describe a decided claim in one line."""
    return (
        f"{claim['claim_id']}: {claim['decision']} ${claim['payout']:,.2f}"
        f" ({claim['status']})"
    )


def record_failure(claim_id: str, error: str) -> str:
    """Record a failed try and say where the claim now stands."""
    claim = api.post(f"/api/claims/{claim_id}/failure", {"error": error})
    if claim["status"] == "waiting":
        return f"{claim_id}: failed ({error}), back in the queue"
    return f"{claim_id}: failed twice, left for a handler"


def attempt_claim(claim_id: str, run_id: int, llm: BaseChatModel | None = None) -> str:
    """Start a claim, run the claim agent on it once, and return the result."""
    start = {"run_id": run_id}
    refusal = api.post_or_refusal(f"/api/claims/{claim_id}/start", start)
    if refusal:
        return f"{claim_id}: not started ({refusal})"
    try:
        run(claim_id, f"run-{run_id}-{claim_id}-{uuid.uuid4()}", llm)
        error = "The agent finished without recording a decision"
    except Exception as exception:
        error = f"{type(exception).__name__}: {exception}"[:ERROR_LENGTH]
    claim = api.get(f"/api/claims/{claim_id}")
    if claim["status"] == "in_progress":
        return record_failure(claim_id, error)
    return outcome(claim)
