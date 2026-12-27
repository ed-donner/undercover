"""Work the claims queue from the command line: uv run -m agent [--max N | CLAIM_ID]."""

import argparse

from agent.main import work
from agent.queue import run_queue, waiting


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
        print(work(args.claim_id), flush=True)
        return
    count = len(waiting())
    if count == 0:
        print("No claims are waiting.")
        return
    print(f"\n{run_queue(args.max or count)}")


if __name__ == "__main__":
    main()
