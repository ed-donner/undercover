"""Run the UnderCover Agent: on every waiting claim, or on the claim named."""

import sys
import uuid

from agent import api
from agent.main import run


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    return [c["claim_id"] for c in api.get("/api/claims") if c["status"] == "waiting"]


def work(claim_id: str, run_id: int) -> None:
    """Run the agent on one claim and print its decision."""
    run(claim_id, str(uuid.uuid4()), run_id)
    claim = api.get(f"/api/claims/{claim_id}")
    print(
        f"{claim_id}: {claim['decision']} ${claim['payout']:,.2f} ({claim['status']})"
    )


def main(claim_ids: list[str]) -> None:
    """Work the claims named, or every waiting claim, as one run."""
    claim_ids = claim_ids or waiting_claims()
    run_id = api.post("/api/runs", {"cap": len(claim_ids)})["run_id"]
    for claim_id in claim_ids:
        work(claim_id, run_id)


if __name__ == "__main__":
    main(sys.argv[1:])
