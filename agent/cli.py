"""Command-line processing for one claim or the waiting queue."""

import argparse
import sys
from uuid import uuid4

import httpx

from agent.main import backend, run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process UnderCover waiting claims")
    parser.add_argument("claim_id", nargs="?", help="A single waiting claim ID")
    args = parser.parse_args(argv)
    try:
        with backend() as client:
            response = client.get("/api/claims")
            response.raise_for_status()
            waiting = [
                claim["claim_id"]
                for claim in response.json()
                if claim["state"] == "waiting"
            ]
    except httpx.HTTPError as error:
        print(
            f"Cannot read the queue ({type(error).__name__}); start the backend first.",
            file=sys.stderr,
        )
        return 1
    if args.claim_id and args.claim_id not in waiting:
        print(f"{args.claim_id}: not found or not waiting", file=sys.stderr)
        return 1
    failed = False
    for claim_id in [args.claim_id] if args.claim_id else waiting:
        try:
            print(run(claim_id, str(uuid4())))
        except Exception as error:
            failed = True
            print(
                f"{claim_id}: failed ({type(error).__name__}); inspect claim activity.",
                file=sys.stderr,
            )
    if not waiting:
        print("No waiting claims.")
    return int(failed)
