"""Fresh per-claim worker using selective policy and manual lookups."""

import json
from typing import Literal

from fastapi import status
from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool

import agent.client as client_mod
from agent.client import (
    CLIENT_ERROR_MAX,
    CLIENT_ERROR_MIN,
    StepRecorder,
    active_claim_id,
    api_call,
    error_detail,
    fetch_instructions,
    model,
    post_step,
)

DocName = Literal["policy_wording", "claims_manual"]


@tool
def get_claim(claim_id: str) -> str:
    """Fetch a claim's story, claimed items, and attached documents."""
    result = api_call("GET", f"/api/claims/{claim_id}")
    return result if isinstance(result, str) else json.dumps(result, indent=2)


@tool
def get_policy(policy_id: str) -> str:
    """Fetch a policy record, its plan limits, deductible, and add-ons."""
    result = api_call("GET", f"/api/policies/{policy_id}")
    return result if isinstance(result, str) else json.dumps(result, indent=2)


@tool
def get_customer(customer_id: str) -> str:
    """Fetch a customer's profile and prior claim history."""
    result = api_call("GET", f"/api/customers/{customer_id}")
    return result if isinstance(result, str) else json.dumps(result, indent=2)


@tool
def list_sections(doc_name: DocName) -> str:
    """List the indexed sections of policy_wording or claims_manual."""
    result = api_call("GET", f"/api/documents/{doc_name}/sections")
    return result if isinstance(result, str) else json.dumps(result, indent=2)


@tool
def read_section(doc_name: DocName, section_id: str) -> str:
    """Read one section from policy_wording or claims_manual by section_id."""
    result = api_call("GET", f"/api/documents/{doc_name}/sections/{section_id}")
    if isinstance(result, str):
        return result
    claim_id = active_claim_id.get()
    if claim_id:
        post_step(
            claim_id,
            "read",
            f"Read {doc_name} {section_id}",
            str(result["title"]),
        )
    return str(result["content"])


@tool
def search_guidance(query: str) -> str:
    """Search policy_wording and claims_manual for sections matching query terms."""
    result = api_call("POST", "/api/documents/search", {"query": query})
    if isinstance(result, str):
        return result
    claim_id = active_claim_id.get()
    if claim_id:
        titles = ", ".join(f"{hit['doc_name']}/{hit['section_id']}" for hit in result)
        post_step(claim_id, "search", f"Searched guidance: {query}", titles or "none")
    return json.dumps(result, indent=2)


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    rationale: str,
    policy_section: str,
) -> str:
    """Record the claim decision, payout in USD, 2-3 sentence rationale, and section."""
    result = api_call(
        "POST",
        f"/api/claims/{claim_id}/decide",
        {
            "decision": decision,
            "payout": payout,
            "rationale": rationale,
            "policy_section": policy_section,
        },
    )
    if isinstance(result, str):
        return result
    return f"Recorded {decision} (${payout:,.2f}); status is {result['status']}."


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim; payouts over $1,000.00 require handler sign-off."""
    with client_mod.backend() as client:
        response = client.post(f"/api/claims/{claim_id}/pay", json={"amount": amount})
    if response.status_code == status.HTTP_403_FORBIDDEN:
        return (
            "Payment blocked: payouts over $1,000.00 require handler sign-off. "
            "The claim is waiting for sign-off."
        )
    if CLIENT_ERROR_MIN <= response.status_code < CLIENT_ERROR_MAX:
        return error_detail(response)
    response.raise_for_status()
    return f"Paid ${amount:,.2f} on {claim_id}."


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    list_sections,
    read_section,
    search_guidance,
    record_decision,
    pay_claim,
]


def _handle_failure(claim_id: str, reason: str) -> str:
    with client_mod.backend() as client:
        current = client.get(f"/api/claims/{claim_id}")
        if current.is_success and current.json()["status"] != "in_progress":
            data = current.json()
            payout = data["payout"] or 0.0
            return f"{claim_id}: {data['decision']} ${payout:,.2f} ({data['status']})"
        failed = client.post(f"/api/claims/{claim_id}/fail", json={"reason": reason})
    failed.raise_for_status()
    data = failed.json()
    return (
        f"{claim_id}: failed ({data['status']}, attempt {data['attempts']}) - {reason}"
    )


def run_claim(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Process one claim in a fresh agent context and return a one-line summary."""
    with client_mod.backend() as client:
        started = client.post(f"/api/claims/{claim_id}/start")
    if started.status_code == status.HTTP_409_CONFLICT:
        return error_detail(started)
    started.raise_for_status()

    instructions = str(fetch_instructions()["claim_instructions"])
    post_step(claim_id, "start", f"Started {claim_id}", f"Thread {thread_id}")
    token = active_claim_id.set(claim_id)
    try:
        worker = create_agent(
            llm or model(),
            tools=CLAIM_TOOLS,
            system_prompt=instructions,
            middleware=[ModelRetryMiddleware(max_retries=3)],
        )
        result = worker.invoke(
            {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
            config={
                "configurable": {"thread_id": thread_id},
                "callbacks": [StepRecorder(claim_id)],
            },
        )
        reply = result["messages"][-1].text
        with client_mod.backend() as client:
            latest = client.get(f"/api/claims/{claim_id}").json()
        if latest["status"] == "in_progress":
            return _handle_failure(
                claim_id, "Agent finished without recording a decision"
            )
        post_step(claim_id, "complete", f"Finished {claim_id}", reply)
        payout = latest["payout"] or 0.0
        return f"{claim_id}: {latest['decision']} ${payout:,.2f} ({latest['status']})"
    except Exception as exc:
        return _handle_failure(claim_id, str(exc) or type(exc).__name__)
    finally:
        active_claim_id.reset(token)
