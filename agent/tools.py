"""The agent's tools. Each one calls a single backend operation."""

from langchain_core.tools import tool

from agent import api


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim: the customer's story, the items claimed and the documents."""
    return api.get_reply(f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy with its plan's limits, deductible and add-ons."""
    return api.get_reply(f"/api/policies/{policy_id}")


@tool
def get_customer(customer_id: str) -> str:
    """Get a customer with their earlier claims."""
    return api.get_reply(f"/api/customers/{customer_id}")


@tool
def get_policy_wording() -> str:
    """Get the policy wording, which every decision follows."""
    return api.get("/api/policy-wording")["text"]


@tool
def record_decision(
    claim_id: str, decision: str, payout: float, reason: str, policy_section: str
) -> str:
    """Record the decision (approve, decline or refer), payout, reason and section."""
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return api.post_reply(f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its approved payout."""
    return api.post_reply(f"/api/claims/{claim_id}/pay", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    get_policy_wording,
    record_decision,
    pay_claim,
]
