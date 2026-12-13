"""Command line: `uv run -m agent [--max 5]` or `uv run -m agent CLM-1001`."""

import argparse
import sys

from langchain_core.language_models import BaseChatModel

from agent.main import call
from agent.queue import ClaimModel, run_queue, work_one


def main(
    args: list[str],
    llm: BaseChatModel | None = None,
    claim_model: ClaimModel | None = None,
) -> None:
    """Work one named claim, or run the queue, capped by --max."""
    parser = argparse.ArgumentParser(prog="uv run -m agent")
    parser.add_argument("claim_id", nargs="?", help="work this one claim")
    parser.add_argument("--max", type=int, help="the most claims to work")
    options = parser.parse_args(args)
    if options.claim_id:
        work_one(options.claim_id, claim_model)
        return
    waiting = sum(c["state"] == "waiting" for c in call("GET", "/api/claims"))
    cap = min(options.max or waiting, waiting)
    if cap == 0:
        print("No claims are waiting.")
        return
    print(f"\n{run_queue(cap, llm, claim_model)}")


if __name__ == "__main__":
    main(sys.argv[1:])
