"""Work the claims queue: `uv run -m agent`, or `uv run -m agent CLM-1001`."""

import sys
from uuid import uuid4

from agent.main import backend, run


def waiting_claims() -> list[str]:
    """Return the waiting claims in queue order."""
    with backend() as client:
        claims = client.get("/api/claims").raise_for_status().json()
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def outcome(claim_id: str) -> str:
    """Describe where a claim ended up, in one line."""
    with backend() as client:
        claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
    decision = claim["decision"]
    if decision is None:
        return f"{claim_id}: no decision, {claim['status']}"
    return (
        f"{claim_id}: {decision['decision']}, ${decision['payout']:,.2f}, "
        f"{claim['status']}"
    )


def main(claim_ids: list[str]) -> None:
    """Run the agent on the claims given, or on every waiting claim."""
    for claim_id in claim_ids or waiting_claims():
        run(claim_id, str(uuid4()))
        print(outcome(claim_id), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
