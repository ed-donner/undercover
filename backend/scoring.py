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


def score(decision: str, payout_cents: int, handler: dict[str, Any]) -> dict[str, Any]:
    """Compare a decision with the handler's, allowing $1.00 either way on payout."""
    return {
        "decision_correct": decision == handler["decision"],
        "payout_correct": abs(payout_cents - round(handler["payout"] * 100))
        <= PAYOUT_TOLERANCE_CENTS,
        "handler_decision": handler["decision"],
        "handler_payout": handler["payout"],
    }
