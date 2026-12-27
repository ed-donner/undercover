"""Work the claims queue from the command line: uv run -m agent [CLAIM_ID]."""

import argparse

from agent.main import work
from agent.tools import api


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    claims = api("GET", "/api/claims").raise_for_status().json()
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def main(argv: list[str] | None = None) -> None:
    """Work the claim given, or every waiting claim in queue order."""
    parser = argparse.ArgumentParser(
        prog="uv run -m agent",
        description="Work every waiting claim in queue order, or one claim.",
    )
    parser.add_argument("claim_id", nargs="?", help="a claim id, such as CLM-1001")
    args = parser.parse_args(argv)
    for claim_id in [args.claim_id] if args.claim_id else waiting_claims():
        print(work(claim_id), flush=True)


if __name__ == "__main__":
    main()
