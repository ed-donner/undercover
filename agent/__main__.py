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
from agent.main import Usage
from agent.queue_agent import run_queue

USAGE = "Usage: uv run -m agent [--cap N | CLM-1001]"


def euros(amount: float | None) -> str:
    """Format a small cost in euros, or say it could not be converted."""
    return "cost not converted" if amount is None else f"€{amount:,.4f}"


def tally(usage: Usage) -> str:
    """Describe model calls and tokens in and out."""
    return (
        f"{usage.model_calls} model calls, {usage.input_tokens:,} tokens in,"
        f" {usage.output_tokens:,} out"
    )


def show(report: Report) -> str:
    """Put a claim's report, its time and what it cost on one line."""
    return (
        f"{report.line} ({tally(report.usage)}, {report.seconds:.1f} seconds,"
        f" {euros(report.cost_eur)})"
    )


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
    reports = outcome.reports
    claims = Usage(
        sum(r.usage.model_calls for r in reports),
        sum(r.usage.input_tokens for r in reports),
        sum(r.usage.output_tokens for r in reports),
    )
    costs = [r.cost_eur for r in reports]
    cost = None if None in costs else sum(c for c in costs if c is not None)
    print(f"\nThe run {outcome.status}. Summary for the handlers:\n{outcome.summary}\n")
    print(f"{len(reports)} claims worked in {seconds:.0f} seconds.")
    print(f"Claim agents: {tally(claims)}, {euros(cost)}.")
    print(
        f"Queue agent: {tally(outcome.usage)}, billed ${outcome.usage.cost_usd:,.4f}."
    )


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
