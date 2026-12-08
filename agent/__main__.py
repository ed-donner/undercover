"""Run the UnderCover Agent: on every waiting claim, or on the claims named."""

import sys

from agent import api
from agent.attempt import attempt_claim

TRIES = 2


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    return [c["claim_id"] for c in api.get("/api/claims") if c["status"] == "waiting"]


def work(claim_id: str, run_id: int) -> None:
    """Work one claim, trying again if it comes back to the queue."""
    for _ in range(TRIES):
        print(attempt_claim(claim_id, run_id))
        if api.get(f"/api/claims/{claim_id}")["status"] != "waiting":
            return


def main(claim_ids: list[str]) -> None:
    """Work the claims named, or every waiting claim, as one run."""
    claim_ids = claim_ids or waiting_claims()
    run_id = api.post("/api/runs", {"cap": len(claim_ids)})["run_id"]
    for claim_id in claim_ids:
        work(claim_id, run_id)


if __name__ == "__main__":
    main(sys.argv[1:])
