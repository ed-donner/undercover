"""Command line: `uv run -m agent`, or `uv run -m agent CLM-1001` for one claim."""

import sys
import uuid

from langchain_core.language_models import BaseChatModel

from agent.main import call, run


def main(args: list[str], llm: BaseChatModel | None = None) -> None:
    """Work the named claim, or every waiting claim in queue order."""
    if args:
        claim_ids = args
    else:
        claims = call("GET", "/api/claims")
        claim_ids = [c["claim_id"] for c in claims if c["state"] == "waiting"]
    for claim_id in claim_ids:
        run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}", llm)
        claim = call("GET", f"/api/claims/{claim_id}")
        decision = claim["decision"]
        outcome = (
            f"{decision['decision']} ${decision['payout']:,.2f}"
            if decision
            else "no decision"
        )
        print(f"{claim_id}: {outcome} ({claim['state']})")


if __name__ == "__main__":
    main(sys.argv[1:])
