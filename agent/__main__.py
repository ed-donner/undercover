"""Command-line entry point for the UnderCover Agent."""

import argparse
import sys
from uuid import uuid4

import httpx

from agent.main import RunError, run, waiting_claim_ids


def main(argv: list[str] | None = None) -> int:
    """Work a selected claim or the waiting queue."""
    parser = argparse.ArgumentParser(description="Work the UnderCover claims queue.")
    parser.add_argument("claim_id", nargs="?", help="Work only this claim ID.")
    args = parser.parse_args(argv)
    try:
        claims = [args.claim_id] if args.claim_id else waiting_claim_ids()
    except httpx.HTTPError as error:
        print(f"Could not load the queue: {error}", file=sys.stderr)
        return 1
    if not claims:
        print("No waiting claims.")
        return 0

    failed = False
    for claim_id in claims:
        try:
            result = run(claim_id, str(uuid4()))
        except (httpx.HTTPError, RunError) as error:
            print(f"{claim_id}: {error}", file=sys.stderr)
            failed = True
            continue
        decision = result["decision"]
        payout = decision["payout_cents"] / 100
        status = result["status"].replace("_", " ")
        print(f"{claim_id}: {decision['outcome']}, ${payout:,.2f} ({status})")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
