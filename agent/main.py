"""The UnderCover Agent, which decides claims through the backend's API."""

import json
import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
NO_DECISION = (
    "The agent finished without recording a decision,"
    " so the claim is back in the queue."
)


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def refusal(response: httpx.Response) -> str | None:
    """Return the backend's refusal as text the model can read, or None if it agreed."""
    if response.is_client_error:
        return f"Refused: {response.json()['detail']}"
    response.raise_for_status()
    return None


def make_tools(client: httpx.Client, run_claim_id: str) -> list[BaseTool]:
    """Build the agent's tools; the two that act are bound to the run's claim."""

    @tool
    def get_claim(claim_id: str) -> str:
        """Get a claim: the story, the items claimed and the supporting documents."""
        response = client.get(f"/api/claims/{claim_id}")
        return refusal(response) or response.text

    @tool
    def get_policy(policy_id: str) -> str:
        """Get a policy: its plan's limits, deductible, add-ons, trip and travelers."""
        response = client.get(f"/api/policies/{policy_id}")
        return refusal(response) or response.text

    @tool
    def get_claim_history(customer_id: str) -> str:
        """Get a customer's earlier claims with UnderCover."""
        response = client.get(f"/api/customers/{customer_id}/history")
        return refusal(response) or response.text

    @tool
    def get_policy_wording() -> str:
        """Get the policy wording, the contract that every decision must follow."""
        response = client.get("/api/policy-wording")
        return refusal(response) or response.json()["text"]

    @tool
    def record_decision(
        decision: Literal["approve", "decline", "refer"],
        payout: float,
        calculation: str,
        reason: str,
        policy_section: str,
    ) -> str:
        """Record your decision on this claim, with the payout and the reasons."""
        response = client.post(
            f"/api/claims/{run_claim_id}/decision",
            json={
                "decision": decision,
                "payout": payout,
                "calculation": calculation,
                "reason": reason,
                "policy_section": policy_section,
            },
        )
        return (
            refusal(response) or f"Recorded. The claim is {response.json()['status']}."
        )

    @tool
    def pay_claim(amount: float) -> str:
        """Pay this claim the approved payout, in US dollars."""
        response = client.post(
            f"/api/claims/{run_claim_id}/pay", json={"amount": amount}
        )
        return refusal(response) or f"Paid ${amount:,.2f}."

    return [
        get_claim,
        get_policy,
        get_claim_history,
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


def describe(message: BaseMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent into steps for the dashboard."""
    if isinstance(message, ToolMessage):
        return [("tool_result", f"{message.name}: {message.text}")]
    steps = [("message", str(message.text))] if message.text else []
    if isinstance(message, AIMessage):
        steps += [
            ("tool_call", f"{call['name']}({json.dumps(call['args'])})")
            for call in message.tool_calls
        ]
    return steps


def record(client: httpx.Client, claim_id: str, thread_id: str, kind: str, text: str):
    """Record one step with the backend."""
    client.post(
        f"/api/claims/{claim_id}/steps",
        json={"thread_id": thread_id, "kind": kind, "text": text},
    ).raise_for_status()


def work(
    client: httpx.Client, claim_id: str, thread_id: str, llm: BaseChatModel
) -> str:
    """Run the agent on a claim, recording each step, and return its final reply."""
    instructions = client.get("/api/instructions").raise_for_status().json()["text"]
    agent = create_agent(
        llm, tools=make_tools(client, claim_id), system_prompt=instructions
    )
    request = {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]}
    reply = ""
    for update in agent.stream(
        request,  # type: ignore[arg-type]
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            messages: list[Any] = (node or {}).get("messages", [])
            for message in messages:
                for kind, text in describe(message):
                    record(client, claim_id, thread_id, kind, text)
                if isinstance(message, AIMessage) and message.text:
                    reply = str(message.text)
    return reply


def release_if_undecided(client: httpx.Client, claim_id: str) -> bool:
    """Return the claim to the queue if no decision was recorded."""
    claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
    if claim["decision"] is not None:
        return False
    client.post(f"/api/claims/{claim_id}/release").raise_for_status()
    return True


def waiting_claims() -> list[str]:
    """Return the ids of the claims waiting in the queue, in queue order."""
    with backend() as client:
        claims = client.get("/api/claims").raise_for_status().json()
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    with backend() as client:
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
        try:
            reply = work(client, claim_id, thread_id, llm or model())
        except Exception as error:
            record(client, claim_id, thread_id, "error", f"The run failed: {error}")
            release_if_undecided(client, claim_id)
            raise
        if release_if_undecided(client, claim_id):
            record(client, claim_id, thread_id, "error", NO_DECISION)
        return reply
