"""Run the UnderCover Agent on the queue, or on the claims named."""

import argparse
import sys

from agent import api
from agent.attempt import attempt_claim
from agent.queue_agent import work_queue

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


def work_named(claim_ids: list[str]) -> None:
    """Work the claims named, in one run, without the queue agent."""
    run_id = api.post("/api/runs", {"cap": len(claim_ids)})["run_id"]
    for claim_id in claim_ids:
        work(claim_id, run_id)


def main(arguments: list[str]) -> None:
    """Work the claims named, or run the queue agent up to the cap."""
    parser = argparse.ArgumentParser(prog="uv run -m agent")
    parser.add_argument("claim_ids", nargs="*", help="claims to work, such as CLM-1001")
    parser.add_argument("--cap", type=int, help="the most claims a run may work")
    args = parser.parse_args(arguments)
    if args.claim_ids:
        work_named(args.claim_ids)
        return
    cap = args.cap or len(waiting_claims())
    if cap == 0:
        print("No claims are waiting.")
        return
    work_queue(cap)


if __name__ == "__main__":
    main(sys.argv[1:])
