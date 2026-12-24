"""Run the documented CLI with a scripted model against an isolated test server."""

import argparse
import runpy
import sys
import time
from collections.abc import Iterator

from langchain_core.messages import AIMessage

from agent import main
from agent.tests.stubs import scripted


def paced(messages: Iterator[AIMessage | str]) -> Iterator[AIMessage | str]:
    for message in messages:
        time.sleep(0.35)
        yield message


def smoke() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("claim_id")
    parser.add_argument("payout")
    parser.add_argument("outcome")
    parser.add_argument("--slow", action="store_true")
    parser.add_argument("--queue", action="store_true")
    args = parser.parse_args()

    with main.backend() as client:
        response = client.get(f"/api/claims/{args.claim_id}")
        response.raise_for_status()
        source = response.json()["source"]

    def stub():
        result = scripted(
            args.payout,
            args.outcome,
            evidence_ids=(source["policy_id"], source["customer_id"]),
        )
        if args.slow:
            result.messages = paced(result.messages)
        return result

    main.model = stub
    sys.argv = ["agent"] if args.queue else ["agent", args.claim_id]
    runpy.run_module("agent", run_name="__main__")


if __name__ == "__main__":
    smoke()
