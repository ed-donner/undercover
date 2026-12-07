"""Work claims from the command line: uv run -m agent [CLAIM_ID]"""

import sys
from uuid import uuid4

from agent.main import run
from agent.tools import send


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    claims = send("GET", "/api/claims")
    return [c["claim_id"] for c in claims if c["status"] == "waiting"]


def work(claim_id: str) -> None:
    """Run the agent on one claim and print where the claim ends up."""
    print(f"{claim_id}: working", flush=True)
    run(claim_id, str(uuid4()))
    claim = send("GET", f"/api/claims/{claim_id}")
    payout = f"${claim['payout']:,.2f}" if claim["payout"] is not None else "no payout"
    paid = ", paid" if claim["paid_amount"] is not None else ""
    print(f"{claim_id}: {claim['decision']} {payout} ({claim['status']}{paid})")


def main(claim_ids: list[str]) -> None:
    """Work the claims given, or every waiting claim in queue order."""
    claim_ids = claim_ids or waiting_claims()
    if not claim_ids:
        print("No claims are waiting.")
    for claim_id in claim_ids:
        work(claim_id)


if __name__ == "__main__":
    main(sys.argv[1:])
