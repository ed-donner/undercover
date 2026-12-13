"""UnderCover's rules for reporting on claims and for what a run still owes."""

from typing import Any

from agent import api


def outcome(claim: dict[str, Any], reason: str) -> str:
    """Return the one line a claim agent reports back."""
    claim_id, state, decision = claim["claim_id"], claim["state"], claim["decision"]
    if decision:
        return (
            f"{claim_id}: {decision['decision']} ${decision['payout']:,.2f} ({state})"
        )
    where = "left for a handler" if state == "needs_handler" else "back in the queue"
    return f"{claim_id}: failed ({reason}), {where}"


def waiting() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    return [c["claim_id"] for c in api.list_claims() if c["state"] == "waiting"]


def still_to_work(started: set[str], cap: int) -> list[str]:
    """Return waiting claims a run should still work: its retries, then new ones."""
    ids = waiting()
    retries = [claim_id for claim_id in ids if claim_id in started]
    new = [claim_id for claim_id in ids if claim_id not in started]
    return retries + new[: cap - len(started)]
