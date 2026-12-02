"""Run the real pilot agent with scripted model replies for browser tests."""

import argparse
from collections.abc import Iterator
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent.main import run

CASES = {
    "CLM-1001": (
        "approve",
        42000,
        3,
        [
            "The carrier confirmed a qualifying delay.",
            "The submitted receipts support a payout of $420.00.",
        ],
    ),
    "CLM-1002": (
        "approve",
        100000,
        5,
        [
            "The carrier's documents establish the loss.",
            "The eligible items total $1,000.00 after policy limits.",
        ],
    ),
    "CLM-1003": (
        "approve",
        100001,
        7,
        [
            "The medical bill supports emergency treatment on the covered trip.",
            "Eligible charges after the deductible are $1,000.01.",
        ],
    ),
    "CLM-1013": (
        "refer",
        0,
        3,
        [
            "The policy requires evidence of departure and delay.",
            "A handler should confirm the departure times with the carrier.",
        ],
    ),
    "CLM-1015": (
        "decline",
        0,
        2,
        [
            "The trip interruption was for a reason outside the named cover.",
            "The wording limits this benefit to the specified events.",
        ],
    ),
    "CLM-1016": (
        "approve",
        190000,
        7,
        [
            "The medical evidence establishes eligible emergency treatment.",
            "The eligible payout after the deductible is $1,900.00.",
        ],
    ),
}


class BrowserModel(GenericFakeChatModel):
    """Return the scripted decision through LangChain's tool interface."""

    def bind_tools(self, tools, **kwargs):
        return self


def replies(claim_id: str, gate: Path | None) -> Iterator[AIMessage]:
    """Wait for the browser assertion when a gate is supplied."""
    if gate is not None:
        deadline = monotonic() + 30
        while not gate.exists():
            if monotonic() >= deadline:
                raise TimeoutError("The browser did not release the agent fixture")
            sleep(0.05)
    outcome, payout, section, reason = CASES[claim_id]
    yield AIMessage(
        content="",
        tool_calls=[
            {
                "name": "record_decision",
                "args": {
                    "outcome": outcome,
                    "payout_cents": payout,
                    "policy_section": section,
                    "reason_sentences": reason,
                },
                "id": "browser-decision",
            }
        ],
    )
    yield AIMessage(content="Decision saved.")


def main() -> None:
    """Run one scripted test claim through the API."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("claim_id", choices=sorted(CASES))
    parser.add_argument("--gate", type=Path)
    args = parser.parse_args()
    model = BrowserModel(messages=replies(args.claim_id, args.gate))
    run(args.claim_id, str(uuid4()), model)


if __name__ == "__main__":
    main()
