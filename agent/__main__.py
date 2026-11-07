"""Run the UnderCover Agent on every waiting claim, or on one.

uv run -m agent             decides every claim waiting in the queue
uv run -m agent CLM-1001    decides one claim
"""

import sys
import uuid

from agent.main import run, waiting_claims


def run_queue() -> None:
    """Run the agent on each waiting claim in turn, carrying on past a failed run."""
    claim_ids = waiting_claims()
    if not claim_ids:
        print("No claims are waiting.")
        return
    failed = 0
    for number, claim_id in enumerate(claim_ids, start=1):
        print(f"[{number}/{len(claim_ids)}] {claim_id}: ", end="", flush=True)
        try:
            print(run(claim_id, uuid.uuid4().hex))
        except Exception as error:
            failed += 1
            print(f"failed: {error}")
    print(f"Worked {len(claim_ids)} claims, {failed} failed.")


def main(argv: list[str]) -> None:
    """Run the agent on the claim named on the command line, or on the whole queue."""
    if len(argv) > 2:  # noqa: PLR2004
        sys.exit("Usage: uv run -m agent [CLM-1001]")
    if len(argv) == 2:  # noqa: PLR2004
        print(run(argv[1], uuid.uuid4().hex))
    else:
        run_queue()


if __name__ == "__main__":
    main(sys.argv)
