"""Tools that read evidence and write outcomes only through the backend API."""

from decimal import Decimal
from typing import Literal

import httpx
from langchain_core.tools import BaseTool, tool
from pydantic import JsonValue


def claim_tools(client: httpx.Client, claim_id: str, thread_id: str) -> list[BaseTool]:
    path = f"/api/claims/{claim_id}"
    assigned = client.get(path)
    assigned.raise_for_status()
    source = assigned.json()["source"]
    policy_id = source["policy_id"]
    customer_id = source["customer_id"]

    def event(kind: str, summary: str) -> None:
        response = client.post(
            f"{path}/activity",
            json={
                "thread_id": thread_id,
                "kind": kind,
                "summary": summary,
            },
        )
        response.raise_for_status()

    def request(
        method: str, endpoint: str, body: dict[str, JsonValue] | None = None
    ) -> JsonValue:
        event("tool_action", f"{method} {endpoint}")
        response = client.request(method, endpoint, json=body)
        response.raise_for_status()
        event("tool_result", f"{method} {endpoint} completed ({response.status_code})")
        return response.json()

    @tool
    def get_claim() -> JsonValue:
        """Read the assigned claim, full story, claimed items and document text."""
        return request("GET", path)

    @tool
    def get_policy() -> JsonValue:
        """Read the assigned claim's policy, trip, travelers, plan and add-ons."""
        return request("GET", f"/api/policies/{policy_id}")

    @tool
    def get_customer() -> JsonValue:
        """Read the assigned claim's customer and their previous claim history."""
        return request("GET", f"/api/customers/{customer_id}")

    @tool
    def get_plans() -> JsonValue:
        """Read all plan benefits, limits, deductibles and available add-ons."""
        return request("GET", "/api/plans")

    @tool
    def get_policy_wording() -> JsonValue:
        """Read the policy wording that governs this claim."""
        return request("GET", "/api/policy-wording")

    @tool
    def record_decision(
        outcome: Literal["approve", "decline", "refer"],
        payout: Decimal,
        calculation: str,
        explanation: str,
        policy_references: list[int],
    ) -> JsonValue:
        """Save one decision, exact USD payout, calculation, reasons and sections."""
        return request(
            "POST",
            f"{path}/decision",
            {
                "thread_id": thread_id,
                "outcome": outcome,
                "payout": str(payout),
                "calculation": calculation,
                "explanation": explanation,
                "policy_references": list(policy_references),
            },
        )

    @tool
    def pay_claim(amount: Decimal) -> JsonValue:
        """Request a separate simulated payment; larger payouts need human sign-off."""
        return request(
            "POST",
            f"{path}/payment",
            {
                "amount": str(amount),
                "decision_thread_id": thread_id,
            },
        )

    return [
        get_claim,
        get_policy,
        get_customer,
        get_plans,
        get_policy_wording,
        record_decision,
        pay_claim,
    ]
