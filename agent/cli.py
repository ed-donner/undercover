"""Command-line processing for one claim or the waiting queue."""

import argparse
import sys
from uuid import uuid4

import httpx

from agent.main import (
    ClaimUnavailableError,
    RetryError,
    backend,
    failure_description,
    retry,
    run,
)


def retry_one(claim_id: str) -> int:
    try:
        print(retry(claim_id, str(uuid4())))
    except RetryError as error:
        print(f"{claim_id}: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"{claim_id}: retry failed ({failure_description(error)}); "
            "inspect claim activity.",
            file=sys.stderr,
        )
        return 1
    return 0


def process_one(claim_id: str, *, skip_reserved: bool) -> bool:
    try:
        print(run(claim_id, str(uuid4())))
    except ClaimUnavailableError:
        if skip_reserved:
            print(f"{claim_id}: skipped (reserved by another caller)")
            return True
        print(f"{claim_id}: no longer waiting", file=sys.stderr)
        return False
    except Exception as error:
        print(
            f"{claim_id}: failed ({failure_description(error)}); "
            "inspect claim activity.",
            file=sys.stderr,
        )
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process UnderCover waiting claims")
    parser.add_argument("claim_id", nargs="?", help="A single waiting claim ID")
    parser.add_argument(
        "--retry", action="store_true", help="Retry one failed undecided claim"
    )
    args = parser.parse_args(argv)
    if args.retry:
        if not args.claim_id:
            parser.error("--retry requires a claim ID")
        return retry_one(args.claim_id)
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
        if not process_one(claim_id, skip_reserved=not bool(args.claim_id)):
            failed = True
    if not waiting:
        print("No waiting claims.")
    return int(failed)
