"""The direct route's claim-agent operations on the UnderCover backend."""

import os
from typing import Any, Literal

from agent.connection import Refused, backend_client

DecisionKind = Literal["approve", "decline", "refer"]
Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]


def backend_url() -> str:
    """Read the app's address after entry points have loaded their environment."""
    return os.getenv(
        "UNDERCOVER_API",
        os.getenv("UNDERCOVER_BACKEND", "http://localhost:8000"),
    ).rstrip("/")


def call(method: str, path: str, **request: Any) -> Any:
    """Send one API-key-authenticated operation and return JSON or a refusal."""
    with backend_client(backend_url(), timeout=180) as client:
        response = client.request(method, path, **request)
    if response.is_error:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise Refused(response.status_code, str(detail))
    return response.json()


def get_claim(claim_id: str) -> dict[str, Any]:
    return call("GET", f"/api/claims/{claim_id}")


def get_policy(policy_id: str) -> dict[str, Any]:
    return call("GET", f"/api/policies/{policy_id}")


def get_claim_history(customer_id: str) -> dict[str, Any]:
    return call("GET", f"/api/customers/{customer_id}/claims")


def calculate_payout(
    claim_id: str,
    benefit: str,
    lines: list[dict[str, Any]],
    paid_by_others: float,
) -> dict[str, Any]:
    return call(
        "POST",
        f"/api/claims/{claim_id}/payout",
        json={
            "benefit": benefit,
            "lines": lines,
            "paid_by_others": paid_by_others,
        },
    )


def record_decision(claim_id: str, **request: Any) -> dict[str, Any]:
    body = {
        key: value
        for key, value in request.items()
        if key in {"decision", "payout", "reason", "section", "decided_by"}
    }
    return call(
        "POST",
        f"/api/claims/{claim_id}/decision",
        json=body,
    )


def pay_claim(claim_id: str, amount: float) -> dict[str, Any]:
    return call("POST", f"/api/claims/{claim_id}/pay", json={"amount": amount})


def hold_payment(claim_id: str, reason: str) -> dict[str, Any]:
    return call(
        "POST", f"/api/claims/{claim_id}/gateway-refusal", json={"reason": reason}
    )


def search_documents(query: str) -> dict[str, Any]:
    policy = call("GET", "/api/references/policy", params={"query": query})
    manual = call("GET", "/api/references/manual", params={"query": query})
    return {"policy": policy["sections"], "manual": manual["sections"]}


def read_section(document: str, number: int) -> dict[str, Any]:
    source = {"policy_wording": "policy", "claims_manual": "manual"}[document]
    return call(
        "GET",
        f"/api/references/{source}/section",
        params={"section": str(number)},
    )
