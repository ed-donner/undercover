"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import status
from langchain.agents import create_agent
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
MAX_DETAIL_CHARS = 500


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def _post_step(claim_id: str, step_type: str, summary: str, detail: str) -> None:
    with backend() as client:
        response = client.post(
            f"/api/claims/{claim_id}/steps",
            json={
                "step_type": step_type,
                "summary": summary,
                "detail": detail[:MAX_DETAIL_CHARS],
            },
        )
        response.raise_for_status()


class StepRecorder(BaseCallbackHandler):
    """Record tool calls to the backend while the agent processes a claim."""

    def __init__(self, claim_id: str) -> None:
        self.claim_id = claim_id

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        **kwargs: Any,
    ) -> None:
        """Log the start of a tool call."""
        name = str(serialized.get("name", "tool"))
        _post_step(self.claim_id, "tool", f"Calling {name}", input_str)

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        """Log the completion of a tool call."""
        _post_step(self.claim_id, "result", "Tool completed", str(output))


@tool
def get_claim(claim_id: str) -> str:
    """Fetch a claim's story, claimed items, and attached documents."""
    with backend() as client:
        response = client.get(f"/api/claims/{claim_id}")
    response.raise_for_status()
    return json.dumps(response.json(), indent=2)


@tool
def get_policy(policy_id: str) -> str:
    """Fetch a policy record, its plan limits, deductible, and add-ons."""
    with backend() as client:
        response = client.get(f"/api/policies/{policy_id}")
    response.raise_for_status()
    return json.dumps(response.json(), indent=2)


@tool
def get_customer(customer_id: str) -> str:
    """Fetch a customer's profile and prior claim history."""
    with backend() as client:
        response = client.get(f"/api/customers/{customer_id}")
    response.raise_for_status()
    return json.dumps(response.json(), indent=2)


@tool
def get_policy_wording() -> str:
    """Fetch the active UnderCover policy wording."""
    with backend() as client:
        response = client.get("/api/policy-wording")
    response.raise_for_status()
    return str(response.json()["content"])


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    rationale: str,
    policy_section: str,
) -> str:
    """Record the claim decision, payout in USD, 2-3 sentence rationale, and section."""
    with backend() as client:
        response = client.post(
            f"/api/claims/{claim_id}/decide",
            json={
                "decision": decision,
                "payout": payout,
                "rationale": rationale,
                "policy_section": policy_section,
            },
        )
    response.raise_for_status()
    data = response.json()
    return f"Recorded {decision} (${payout:,.2f}); status is {data['status']}."


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim; payouts over $1,000.00 require handler sign-off."""
    with backend() as client:
        response = client.post(f"/api/claims/{claim_id}/pay", json={"amount": amount})
    if response.status_code == status.HTTP_403_FORBIDDEN:
        return (
            "Payment blocked: payouts over $1,000.00 require handler sign-off. "
            "The claim is waiting for sign-off."
        )
    response.raise_for_status()
    return f"Paid ${amount:,.2f} on {claim_id}."


TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    get_policy_wording,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def _fetch_instructions() -> str:
    with backend() as client:
        response = client.get("/api/agent/instructions")
    response.raise_for_status()
    return str(response.json()["instructions"])


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    with backend() as client:
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
    instructions = _fetch_instructions()
    _post_step(claim_id, "start", f"Started {claim_id}", f"Thread {thread_id}")
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Process claim {claim_id}."}]},
        config={
            "configurable": {"thread_id": thread_id},
            "callbacks": [StepRecorder(claim_id)],
        },
    )
    reply = result["messages"][-1].text
    _post_step(claim_id, "complete", f"Finished {claim_id}", reply)
    return reply


def waiting_claim_ids() -> list[str]:
    """Return waiting claim IDs in queue order from the backend."""
    with backend() as client:
        response = client.get("/api/claims")
    response.raise_for_status()
    return [c["claim_id"] for c in response.json() if c["status"] == "waiting"]


def run_cli(args: list[str], llm: BaseChatModel | None = None) -> list[str]:
    """Run one named claim or every waiting claim in queue order."""
    claim_ids = [args[0]] if args else waiting_claim_ids()
    outputs: list[str] = []
    for claim_id in claim_ids:
        thread_id = f"{claim_id}-{uuid4().hex[:8]}"
        reply = run(claim_id, thread_id, llm=llm)
        with backend() as client:
            claim = client.get(f"/api/claims/{claim_id}").json()
        payout = claim["payout"] or 0.0
        line = f"{claim_id}  {claim['decision']}  ${payout:,.2f}  ({claim['status']})"
        print(line)
        outputs.append(reply)
    return outputs
