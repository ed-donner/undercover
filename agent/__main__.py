"""Work the claims queue from the command line: uv run -m agent [--max N | CLAIM_ID]."""

import argparse
import sys

from dotenv import load_dotenv

from agent import api, claims


def main(argv: list[str] | None = None) -> None:
    """Work the waiting claims in one run, or one claim on its own."""
    parser = argparse.ArgumentParser(
        prog="uv run -m agent",
        description="Work the waiting claims in one run, or one claim on its own.",
    )
    parser.add_argument("claim_id", nargs="?", help="a claim id, such as CLM-1001")
    parser.add_argument(
        "--max", type=int, metavar="N", help="work at most N claims in the run"
    )
    args = parser.parse_args(argv)
    if args.claim_id and args.max is not None:
        parser.error("give a claim id or --max, not both")
    if args.max is not None and args.max < 1:
        parser.error("--max must be at least 1")
    if args.claim_id:
        try:
            print(claims.work(args.claim_id), flush=True)
        except api.ApiError as refusal:
            sys.exit(str(refusal))
        return
    count = len(api.waiting_claims())
    if count == 0:
        print("No claims are waiting.")
        return
    print(f"\n{claims.run_queue(args.max or count)}")


if __name__ == "__main__":
    load_dotenv(override=True)
    main()
