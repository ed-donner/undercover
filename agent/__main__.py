"""Work the claims queue: uv run -m agent, or uv run -m agent CLM-1001 for one claim."""

import sys
import uuid

from langchain_core.language_models import BaseChatModel

from agent.main import backend, run


def work(claim_id: str, llm: BaseChatModel | None = None) -> None:
    """Work one claim and print where it ended up."""
    run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}", llm)
    with backend() as client:
        claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
    decision = claim["decision"]
    if decision is None:
        print(f"{claim_id}: no decision recorded, the claim is {claim['state']}")
    else:
        print(
            f"{claim_id}: {decision['decision']} ${decision['payout']:,.2f},"
            f" the claim is {claim['state']}"
        )


def main(claim_ids: list[str], llm: BaseChatModel | None = None) -> None:
    """Work the given claims, or every waiting claim in queue order."""
    if not claim_ids:
        with backend() as client:
            claims = client.get("/api/claims").raise_for_status().json()
        claim_ids = [c["claim_id"] for c in claims if c["state"] == "waiting"]
    for claim_id in claim_ids:
        work(claim_id, llm)


if __name__ == "__main__":
    main(sys.argv[1:])
