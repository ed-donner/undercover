"""Run the UnderCover Agent.

uv run -m agent             works every waiting claim in one run
uv run -m agent --cap 5     works at most five waiting claims
uv run -m agent CLM-1001    works one claim
"""

import sys
import time
import uuid

from agent import main
from agent.claim_agent import Report, run_claim
from agent.queue_agent import run_queue

USAGE = "Usage: uv run -m agent [--cap N | CLM-1001]"


def show(report: Report) -> str:
    """Put a claim's report and what it cost on one line."""
    return f"{report.line} ({report.model_calls} model calls, {report.tokens:,} tokens)"


def waiting_count() -> int:
    """Count the claims waiting in the queue."""
    with main.backend() as client:
        claims = client.get("/api/claims").raise_for_status().json()
    return sum(claim["status"] == "waiting" for claim in claims)


def run(cap: int) -> None:
    """Run the queue agent, printing each claim as it finishes, then the summary."""
    print(f"Running the queue, capped at {cap} claims.", flush=True)
    started = time.monotonic()
    outcome = run_queue(cap, on_report=lambda report: print(show(report), flush=True))
    seconds = time.monotonic() - started
    worked = len(outcome.reports)
    calls = sum(report.model_calls for report in outcome.reports)
    tokens = sum(report.tokens for report in outcome.reports)
    print(f"\nThe run {outcome.status}. Summary for the handlers:\n{outcome.summary}\n")
    print(f"{worked} claims worked in {seconds:.0f} seconds.")
    print(
        f"Claim agents: {calls} model calls, {tokens:,} tokens"
        f" ({tokens // max(worked, 1):,} per claim)."
    )
    print(f"Queue agent: {outcome.model_calls} model calls, {outcome.tokens:,} tokens.")


def cap_from(text: str) -> int:
    """Read a cap of at least one claim, or stop with the usage."""
    if not text.isdigit() or int(text) < 1:
        sys.exit(USAGE)
    return int(text)


def main_cli(argv: list[str]) -> None:
    """Run the queue, a capped run of it, or one named claim."""
    args = argv[1:]
    if not args:
        cap = waiting_count()
        if cap == 0:
            print("No claims are waiting.")
            return
        run(cap)
    elif len(args) == 2 and args[0] == "--cap":  # noqa: PLR2004
        run(cap_from(args[1]))
    elif len(args) == 1 and not args[0].startswith("-"):
        print(show(run_claim(args[0], uuid.uuid4().hex)))
    else:
        sys.exit(USAGE)


if __name__ == "__main__":
    main_cli(sys.argv)
