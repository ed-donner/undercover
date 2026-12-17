"""Work claims from the command line.

uv run -m agent             works every waiting claim, in queue order
uv run -m agent CLM-1001    works one claim
"""

import sys
import uuid

from agent.main import get, run

STATUS_LABELS = {
    "waiting": "waiting",
    "in_progress": "in progress",
    "awaiting_sign_off": "waiting for sign-off",
    "decided": "decided",
}


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    return [c["claim_id"] for c in get("/api/claims") if c["status"] == "waiting"]


def summary(claim_id: str) -> str:
    """Describe where a claim stands, in one line."""
    claim = get(f"/api/claims/{claim_id}")
    decision = claim["decision"]
    outcome = (
        "no decision"
        if decision is None
        else f"{decision['decision']:<8} ${decision['payout']:>10,.2f}"
    )
    return f"{claim_id}  {outcome}  {STATUS_LABELS[claim['status']]}"


def main(claim_ids: list[str]) -> None:
    """Work the claims given, or every waiting claim."""
    for claim_id in claim_ids or waiting_claims():
        run(claim_id, str(uuid.uuid4()))
        print(summary(claim_id), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
