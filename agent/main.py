"""The UnderCover Agent."""

import json
import os
from collections.abc import Iterator
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
# Enough retries, with the client's backoff, to wait out a one-minute rate limit,
# such as OpenRouter's 20 requests a minute for new accounts.
MAX_RETRIES = 10
STATUS_LABELS = {
    "in_progress": "in progress",
    "awaiting_sign_off": "waiting for a handler's sign-off",
    "decided": "decided",
}


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def get(path: str) -> Any:
    """Read from the backend."""
    with backend() as client:
        response = client.get(path)
    response.raise_for_status()
    return response.json()


def read(path: str) -> str:
    """Read from the backend for the model, passing on a refusal such as a 404."""
    with backend() as client:
        return client.get(path).text


def post(path: str, body: dict[str, Any]) -> httpx.Response:
    """Send to the backend and return its response, whatever it says."""
    with backend() as client:
        return client.post(path, json=body)


def outcome(response: httpx.Response) -> str:
    """Tell the model what the backend did with a decision or a payment."""
    if response.is_success:
        return f"Done. The claim is now {STATUS_LABELS[response.json()['status']]}."
    return f"Refused: {response.json()['detail']}"


@tool
def get_claim(claim_id: str) -> str:
    """Read a claim: the customer's story, the items claimed and the documents."""
    return read(f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Read a policy: its plan and limits, add-ons, trip and travelers."""
    return read(f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Read a customer's earlier claims with UnderCover."""
    return read(f"/api/customers/{customer_id}/history")


@tool
def get_policy_wording() -> str:
    """Read the policy wording, the contract that every decision follows."""
    return get("/api/policy-wording")["content"]


@tool
def decide_claim(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record your decision on a claim.

    The payout is in US dollars, and 0 unless you approve. The reason is two or
    three sentences. The policy section is the one the decision rests on, such
    as "3. Trip Delay".
    """
    return outcome(
        post(
            f"/api/claims/{claim_id}/decision",
            {
                "decision": decision,
                "payout": payout,
                "reason": reason,
                "policy_section": policy_section,
            },
        )
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout, in US dollars.

    A payout over $1,000 waits until a handler signs off.
    """
    return outcome(post(f"/api/claims/{claim_id}/payment", {"amount": amount}))


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    get_policy_wording,
    decide_claim,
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
        max_retries=MAX_RETRIES,
    )


def steps(message: BaseMessage) -> list[dict[str, str]]:
    """Turn one message from the agent's run into steps for the dashboard."""
    if isinstance(message, ToolMessage):
        return [
            {
                "kind": "tool_result",
                "name": message.name or "tool",
                "content": message.text,
            }
        ]
    found = []
    if message.text:
        found.append({"kind": "reply", "name": "agent", "content": message.text})
    if isinstance(message, AIMessage):
        found += [
            {
                "kind": "tool_call",
                "name": call["name"],
                "content": json.dumps(call["args"]),
            }
            for call in message.tool_calls
        ]
    return found


def new_messages(updates: Iterator[dict[str, Any]]) -> Iterator[BaseMessage]:
    """Yield each message as the agent's graph adds it."""
    for update in updates:
        for node in update.values():
            yield from node["messages"]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim, logging each step, and return its final reply."""
    instructions = get("/api/instructions")["content"]
    post(f"/api/claims/{claim_id}/start", {"thread_id": thread_id}).raise_for_status()
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    updates = agent.stream(
        {"messages": [{"role": "user", "content": f"Please decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    )
    reply = ""
    for message in new_messages(updates):
        for step in steps(message):
            post(
                f"/api/claims/{claim_id}/steps", {"thread_id": thread_id, **step}
            ).raise_for_status()
        if isinstance(message, AIMessage) and message.text:
            reply = message.text
    return reply
