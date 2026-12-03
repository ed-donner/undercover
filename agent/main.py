"""The UnderCover Agent."""

import json
import os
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

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
UNDECIDED = (
    "The agent stopped before it decided this claim, so a handler needs to decide it."
)


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def reply(response: httpx.Response) -> str:
    """Return the backend's reply as text, or why it refused, for the model."""
    if response.is_error:
        return f"Refused with HTTP {response.status_code}: {response.json()['detail']}"
    return response.text


def get(path: str) -> str:
    """Read from the backend."""
    with backend() as client:
        return reply(client.get(path))


def post(path: str, body: dict[str, Any]) -> str:
    """Send to the backend."""
    with backend() as client:
        return reply(client.post(path, json=body))


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim in full: the story, the items claimed and the documents."""
    return get(f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy with its plan's limits, waiting periods, deductible and add-ons."""
    return get(f"/api/policies/{policy_id}")


@tool
def get_customer_history(customer_id: str) -> str:
    """Get a customer's name and earlier claims."""
    return get(f"/api/customers/{customer_id}/history")


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record your decision on a claim. The payout is 0 on a decline or a referral."""
    return post(
        f"/api/claims/{claim_id}/decision",
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay the approved payout on a claim. Over $1,000 it waits for a sign-off."""
    return post(f"/api/claims/{claim_id}/payments", {"amount": amount})


TOOLS = [get_claim, get_policy, get_customer_history, record_decision, pay_claim]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        max_retries=10,
    )


def system_prompt() -> str:
    """Build the system prompt from the instructions and the policy wording."""
    with backend() as client:
        instructions = client.get("/api/instructions").raise_for_status().json()
        wording = client.get("/api/policy-wording").raise_for_status().json()
    return f"{instructions['text']}\n\n---\n\n{wording['text']}"


def steps(message: BaseMessage) -> list[tuple[str, str]]:
    """Turn one message from the agent into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [("tool_result", f"{message.name}: {message.text}")]
    found = [("message", str(message.text))] if message.text else []
    if isinstance(message, AIMessage):
        found += [
            (
                "tool_call",
                f"{call['name']}({json.dumps(call['args'], ensure_ascii=False)})",
            )
            for call in message.tool_calls
        ]
    return found


def work(claim_id: str, thread_id: str, llm: BaseChatModel) -> str:
    """Stream the agent on a claim, recording each step, and return its final reply."""
    agent = create_agent(llm, tools=TOOLS, system_prompt=system_prompt())
    final = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in node["messages"]:
                for kind, text in steps(message):
                    with backend() as client:
                        client.post(
                            f"/api/claims/{claim_id}/steps",
                            json={"kind": kind, "text": text},
                        ).raise_for_status()
                final = message.text
    return final


def refer_if_undecided(claim_id: str) -> None:
    """Refer a claim the agent left without a decision, so none stays in progress."""
    with backend() as client:
        claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
        if claim["status"] == "in_progress":
            client.post(
                f"/api/claims/{claim_id}/decision",
                json={
                    "decision": "refer",
                    "payout": 0,
                    "reason": UNDECIDED,
                    "policy_section": "None",
                },
            ).raise_for_status()


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim, recording each step, and return its final reply."""
    with backend() as client:
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
    try:
        return work(claim_id, thread_id, llm or model())
    finally:
        refer_if_undecided(claim_id)
