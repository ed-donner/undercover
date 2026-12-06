"""The UnderCover Agent."""

import json
import os
from collections import Counter
from typing import Any, Literal
from uuid import uuid4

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
AGENT_FIELDS = ("claim", "policy", "plan", "add_ons", "customer")


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def api_get(path: str) -> Any:
    """GET a path on the backend and return its JSON."""
    with backend() as client:
        response = client.get(path)
    response.raise_for_status()
    return response.json()


def api_post(path: str, body: dict[str, Any]) -> str:
    """POST to the backend and return its reply, or why it refused."""
    with backend() as client:
        response = client.post(path, json=body)
    if response.is_client_error:
        return f"Refused: {json.dumps(response.json()['detail'])}"
    response.raise_for_status()
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim with its policy, plan, add-ons and the customer's earlier claims."""
    detail = api_get(f"/api/claims/{claim_id}")
    return json.dumps({field: detail[field] for field in AGENT_FIELDS})


@tool
def get_policy_wording() -> str:
    """Get the policy wording, which every decision follows."""
    return api_get("/api/policy-wording")["text"]


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim: approve, decline or refer, with the payout."""
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return api_post(f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout."""
    return api_post(f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [get_claim, get_policy_wording, record_decision, pay_claim]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def steps_for(message: BaseMessage) -> list[tuple[str, str, str]]:
    """Turn one message into steps: (kind, name, content)."""
    if isinstance(message, ToolMessage):
        return [("tool_result", message.name or "tool", message.text)]
    steps = []
    if isinstance(message, AIMessage):
        if message.text:
            steps.append(("message", "agent", message.text))
        for call in message.tool_calls:
            steps.append(("tool_call", call["name"], json.dumps(call["args"])))
    return steps


def record_step(claim_id: str, thread_id: str, kind: str, name: str, content: str):
    """Record one step of the agent's work in the backend."""
    step = {"thread_id": thread_id, "kind": kind, "name": name, "content": content}
    with backend() as client:
        client.post(f"/api/claims/{claim_id}/steps", json=step).raise_for_status()


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    with backend() as client:
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
        instructions = client.get("/api/instructions").json()["text"]
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please work claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for output in update.values():
            for message in (output or {}).get("messages", []):
                for kind, name, content in steps_for(message):
                    record_step(claim_id, thread_id, kind, name, content)
                if isinstance(message, AIMessage) and not message.tool_calls:
                    reply = message.text
    return reply


def waiting_claims() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    claims = api_get("/api/claims")
    return [c["claim_id"] for c in claims if c["status"] == "waiting"]


def outcome(claim_id: str) -> tuple[str, str]:
    """Return a claim's decision and a line that describes it."""
    detail = api_get(f"/api/claims/{claim_id}")
    decision = detail["decision"]
    if decision is None:
        return "no decision", f"{claim_id}  no decision"
    line = f"{claim_id}  {decision['decision']}  ${decision['payout']:,.2f}"
    if detail["claim"]["status"] == "awaiting_sign_off":
        line += "  waiting for sign-off"
    return decision["decision"], line


def work_queue(claim_ids: list[str], llm: BaseChatModel | None = None) -> Counter[str]:
    """Run the agent on each claim in turn, print each outcome and the counts."""
    counts: Counter[str] = Counter()
    for claim_id in claim_ids:
        try:
            run(claim_id, str(uuid4()), llm)
        except Exception as error:
            print(f"{claim_id}  failed  {error}", flush=True)
            counts["failed"] += 1
            continue
        decision, line = outcome(claim_id)
        print(line, flush=True)
        counts[decision] += 1
    summary = ", ".join(f"{count} {name}" for name, count in counts.items())
    noun = "claim" if len(claim_ids) == 1 else "claims"
    print(f"Worked {len(claim_ids)} {noun}: {summary or 'none waiting'}")
    return counts
