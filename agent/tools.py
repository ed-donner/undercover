"""The UnderCover Agent's tools, each bound to the one claim the agent is working."""

import json
from typing import Literal

import httpx
from langchain_core.tools import BaseTool, tool


def outcome(response: httpx.Response, done: str) -> str:
    """Describe the result of a decision or a payment, refusals included."""
    if response.is_success:
        return f"{done} The claim is now {response.json()['state']}."
    return f"Refused: {response.json()['detail']}"


def make_tools(client: httpx.Client, claim_id: str) -> list[BaseTool]:
    """Return the agent's tools for one claim; none of them takes a claim id."""
    path = f"/api/claims/{claim_id}"

    @tool
    def get_claim() -> str:
        """Get the claim: the customer's story, the items claimed and the documents."""
        return client.get(path).raise_for_status().text

    @tool
    def get_policy() -> str:
        """Get the policy: trip, travelers, plan limits, deductible and add-ons."""
        return client.get(f"{path}/policy").raise_for_status().text

    @tool
    def get_claim_history() -> str:
        """Get the customer's earlier claims with UnderCover."""
        customer = client.get(f"{path}/customer").raise_for_status().json()
        return json.dumps(
            {"name": customer["name"], "previous_claims": customer["previous_claims"]}
        )

    @tool
    def get_policy_wording() -> str:
        """Get the policy wording, the contract that every decision follows."""
        return client.get("/api/policy-wording").raise_for_status().json()["text"]

    @tool(parse_docstring=True)
    def record_decision(
        decision: Literal["approve", "decline", "refer"],
        payout: float,
        reasons: str,
        policy_section: str,
    ) -> str:
        """Record your decision on the claim.

        Args:
            decision: approve, decline or refer.
            payout: The amount to pay in US dollars, or 0 for a decline or a
                referral.
            reasons: Two or three sentences explaining the decision.
            policy_section: The section of the policy wording the decision
                rests on, such as "5. Baggage and Personal Effects".
        """
        response = client.post(
            f"{path}/decision",
            json={
                "decision": decision,
                "payout": payout,
                "reasons": reasons,
                "policy_section": policy_section,
            },
        )
        return outcome(response, "Decision recorded.")

    @tool
    def pay_claim(amount: float) -> str:
        """Pay the approved payout, in US dollars."""
        response = client.post(f"{path}/payment", json={"amount": amount})
        return outcome(response, f"Paid ${amount:,.2f}.")

    return [
        get_claim,
        get_policy,
        get_claim_history,
        get_policy_wording,
        record_decision,
        pay_claim,
    ]
