"""Run the documented CLI with a scripted model against an isolated test server."""

import argparse
import runpy
import sys
import time
from collections.abc import Iterator

from langchain_core.messages import AIMessage

from agent import main
from agent.tests.stubs import StubModel, call, scripted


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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--queue", action="store_true")
    mode.add_argument("--retry", action="store_true")
    parser.add_argument("--fail", action="store_true")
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
        if args.fail:
            result = StubModel(
                messages=iter(
                    [
                        call("get_claim", {}, 1),
                        AIMessage(content="Test model stopped without a decision."),
                    ]
                )
            )
        if args.slow:
            result.messages = paced(result.messages)
        return result

    main.model = stub
    sys.argv = (
        ["agent"]
        if args.queue
        else ["agent", args.claim_id, *(["--retry"] if args.retry else [])]
    )
    runpy.run_module("agent", run_name="__main__")


if __name__ == "__main__":
    smoke()
