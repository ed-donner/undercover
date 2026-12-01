"""Run the UnderCover Agent on every waiting claim, or on one.

uv run -m agent             decides every claim waiting in the queue
uv run -m agent CLM-1001    decides one claim
"""

import sys
import uuid

from agent import main
from agent.claim_agent import Report, run_claim


def show(report: Report) -> str:
    """Put a claim's report and what it cost on one line."""
    return f"{report.line} ({report.model_calls} model calls, {report.tokens:,} tokens)"


def waiting_claims() -> list[str]:
    """Return the ids of the claims waiting in the queue, in queue order."""
    with main.backend() as client:
        claims = client.get("/api/claims").raise_for_status().json()
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def run_queue() -> None:
    """Run the agent on each waiting claim in turn."""
    claim_ids = waiting_claims()
    if not claim_ids:
        print("No claims are waiting.")
        return
    for number, claim_id in enumerate(claim_ids, start=1):
        print(
            f"[{number}/{len(claim_ids)}] {show(run_claim(claim_id, uuid.uuid4().hex))}"
        )


def main_cli(argv: list[str]) -> None:
    """Run the agent on the claim named on the command line, or on the whole queue."""
    if len(argv) > 2:  # noqa: PLR2004
        sys.exit("Usage: uv run -m agent [CLM-1001]")
    if len(argv) == 2:  # noqa: PLR2004
        print(show(run_claim(argv[1], uuid.uuid4().hex)))
    else:
        run_queue()


if __name__ == "__main__":
    main_cli(sys.argv)
