"""The handlers' own decisions, read only to score claims the agent has decided.

The file is read when results are asked for, and only claims that already have a
decision are scored, so nothing from it can reach the agent while it works. No
agent tool calls the results operation.
"""

import json
from typing import Any

from backend.db import DATA

ANSWER_KEY = DATA / "evals" / "decisions.json"
PAYOUT_TOLERANCE_CENTS = 100


def answer_key() -> dict[str, dict[str, Any]]:
    """Read the handlers' decision and payout on each claim in the queue."""
    decisions = json.loads(ANSWER_KEY.read_text(encoding="utf-8"))
    return {
        d["claim_id"]: {"decision": d["decision"], "payout": d["payout"]}
        for d in decisions
    }


def closeness(agent_cents: int, handler_cents: int) -> float:
    """Say how close two payout totals are: 1.0 when equal, 0.0 at double or half.

    The difference is taken as a share of the smaller total, so being twice as
    high and being half as high both score 0.0, and small differences score close
    to 1.0. Two totals of $0.00 match; one of $0.00 against any other scores 0.0.
    """
    if agent_cents == handler_cents:
        return 1.0
    smaller = min(agent_cents, handler_cents)
    if smaller <= 0:
        return 0.0
    return max(0.0, 1 - abs(agent_cents - handler_cents) / smaller)


def accuracy(decided: list[tuple[str, int, dict[str, Any]]]) -> dict[str, Any]:
    """Score the agent's decided claims as a whole against the handlers' decisions.

    Each item is the agent's decision, its payout in cents and the handler's
    decision. The overall accuracy is the average of the decision accuracy (the
    share of decisions that match) and the payout accuracy (how close the
    agent's total payout is to the handlers').
    """
    if not decided:
        return {
            "claims": 0,
            "decisions_right": 0,
            "decision_accuracy": None,
            "agent_total": 0.0,
            "handler_total": 0.0,
            "payout_accuracy": None,
            "overall_accuracy": None,
        }
    right = sum(decision == handler["decision"] for decision, _, handler in decided)
    agent_cents = sum(payout for _, payout, _ in decided)
    handler_cents = sum(round(handler["payout"] * 100) for _, _, handler in decided)
    decision_accuracy = right / len(decided)
    payout_accuracy = closeness(agent_cents, handler_cents)
    return {
        "claims": len(decided),
        "decisions_right": right,
        "decision_accuracy": decision_accuracy,
        "agent_total": agent_cents / 100,
        "handler_total": handler_cents / 100,
        "payout_accuracy": payout_accuracy,
        "overall_accuracy": (decision_accuracy + payout_accuracy) / 2,
    }


def score(decision: str, payout_cents: int, handler: dict[str, Any]) -> dict[str, Any]:
    """Compare a decision with the handler's, allowing $1.00 either way on payout."""
    return {
        "decision_correct": decision == handler["decision"],
        "payout_correct": abs(payout_cents - round(handler["payout"] * 100))
        <= PAYOUT_TOLERANCE_CENTS,
        "handler_decision": handler["decision"],
        "handler_payout": handler["payout"],
    }
