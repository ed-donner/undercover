"""The UnderCover Agent's tools, each a call to the backend's API."""

from collections.abc import Mapping
from typing import Literal

import httpx
from langchain_core.tools import tool

BACKEND_URL = "http://localhost:8000"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def api(
    method: str, path: str, body: Mapping[str, object] | None = None
) -> httpx.Response:
    """Call the backend's API and return its response."""
    with backend() as client:
        return client.request(method, path, json=body)


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim in full: the customer's story, the items and the documents."""
    return api("GET", f"/api/claims/{claim_id}").text


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: its plan, add-ons, purchase date, trip and travelers."""
    return api("GET", f"/api/policies/{policy_id}").text


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims."""
    return api("GET", f"/api/customers/{customer_id}/history").text


@tool
def get_policy_wording() -> str:
    """Get the policy wording, the contract that every decision rests on."""
    return api("GET", "/api/policy-wording").text


@tool
def decide_claim(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim, and get the claim back with its new status."""
    return api(
        "POST",
        f"/api/claims/{claim_id}/decision",
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    ).text


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout in US dollars."""
    return api("POST", f"/api/claims/{claim_id}/payment", {"amount": amount}).text


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    get_policy_wording,
    decide_claim,
    pay_claim,
]
