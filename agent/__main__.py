"""Work claims: `uv run -m agent` for the queue, `uv run -m agent CLM-1001` for one."""

import sys
from uuid import uuid4

from agent.main import money, run
from agent.tools import send


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    claims = send("GET", "/api/claims").raise_for_status().json()
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def summary(claim_id: str) -> str:
    """Describe where a claim stands after its run, in one line."""
    claim = send("GET", f"/api/claims/{claim_id}").raise_for_status().json()
    status = claim["status"].replace("_", " ")
    decision = claim["decision"]
    if decision is None:
        return f"{claim_id}  no decision  {status}"
    return f"{claim_id}  {decision['decision']}  {money(decision['payout'])}  {status}"


def main(claim_ids: list[str]) -> None:
    """Work the claims named, or every waiting claim."""
    for claim_id in claim_ids or waiting_claims():
        run(claim_id, str(uuid4()))
        print(summary(claim_id), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
