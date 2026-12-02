"""Run the UnderCover Agent against the claims API."""

import json
import os
from typing import Literal
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv()

BACKEND_URL = "http://127.0.0.1:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"

EVIDENCE_FIELDS = (
    "claim_id",
    "claim_type",
    "submitted_on",
    "incident_date",
    "incident_location",
    "summary",
    "story",
    "amount_claimed_cents",
    "items",
    "documents",
    "policy",
    "plan",
    "add_ons",
)


class RunError(Exception):
    """Report an agent run that could not finish."""


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=os.getenv("UNDERCOVER_API", BACKEND_URL), timeout=10)


def model() -> ChatOpenAI:
    """Return the configured OpenRouter model."""
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise RunError("Set OPENROUTER_API_KEY in .env to use the OpenRouter model")
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(key),
        reasoning_effort=None if name else "low",
    )


def _get(client: httpx.Client, path: str):
    return client.get(path).raise_for_status().json()


def _post(client: httpx.Client, path: str, data: dict):
    return client.post(path, json=data).raise_for_status().json()


def waiting_claim_ids() -> list[str]:
    """Read the currently waiting claim IDs in queue order."""
    with backend() as client:
        return [
            claim["claim_id"]
            for claim in _get(client, "/api/claims")
            if claim["status"] == "waiting"
        ]


def _start(client: httpx.Client, path: str, thread: dict[str, str]) -> None:
    try:
        _post(client, f"{path}/start", thread)
    except httpx.TransportError:
        _post(client, f"{path}/start", thread)


def _invoke(
    client: httpx.Client, path: str, thread_id: str, llm: BaseChatModel | None
) -> None:
    @tool
    def record_decision(
        outcome: Literal["approve", "decline", "refer"],
        payout_cents: int,
        reason_sentences: list[str],
        policy_section: int,
    ) -> str:
        """Save this claim’s policy decision, explanation and calculated payout."""
        response = client.post(
            f"{path}/decision",
            json={
                "thread_id": thread_id,
                "outcome": outcome,
                "payout_cents": payout_cents,
                "reason_sentences": reason_sentences,
                "policy_section": policy_section,
            },
        )
        if response.status_code == httpx.codes.UNPROCESSABLE_ENTITY:
            return (
                f"Decision rejected. Correct the fields and try again. {response.text}"
            )
        response.raise_for_status()
        return "Decision saved."

    claim = _get(client, path)
    _post(
        client, f"{path}/activity", {"thread_id": thread_id, "event_type": "claim_read"}
    )
    wording = _get(client, "/api/policy-wording")
    _post(
        client,
        f"{path}/activity",
        {"thread_id": thread_id, "event_type": "policy_wording_read"},
    )
    instructions = _get(client, "/api/agent-instructions")
    evidence = {key: claim[key] for key in EVIDENCE_FIELDS}
    evidence["customer_name"] = claim["customer"]["name"]
    evidence["previous_claims"] = claim["customer"]["previous_claims"]
    content = (
        f"Claim evidence (money fields ending in _cents are integer USD cents):\n"
        f"{json.dumps(evidence, ensure_ascii=False)}\n\n"
        f"Published policy wording:\n{wording['text']}"
    )
    agent = create_agent(
        llm or model(), tools=[record_decision], system_prompt=instructions["text"]
    )
    agent.invoke(
        {"messages": [{"role": "user", "content": content}]},
        config={"configurable": {"thread_id": thread_id}, "recursion_limit": 16},
    )


def _decision(
    client: httpx.Client, path: str, thread_id: str, llm: BaseChatModel | None
):
    try:
        _invoke(client, path, thread_id, llm)
        claim = _get(client, path)
        if claim["decision"] is None:
            raise RunError("The agent finished without recording a decision")
    except Exception as error:
        try:
            claim = _get(client, path)
            if claim["decision"] is not None:
                return claim
            _post(client, f"{path}/release", {"thread_id": thread_id})
        except httpx.HTTPError as cleanup_error:
            raise RunError(
                f"{error}. Could not verify or release the claim: {cleanup_error}"
            ) from error
        raise RunError(str(error)) from error
    return claim


def _pay(client: httpx.Client, path: str, amount_cents: int):
    body = {"amount_cents": amount_cents}
    try:
        return _post(client, f"{path}/payment", body)
    except httpx.TransportError:
        saved = _get(client, path)["payment"]
        return saved if saved is not None else _post(client, f"{path}/payment", body)


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> dict:
    """Work one claim and return its saved result."""
    path = f"/api/claims/{quote(claim_id, safe='')}"
    with backend() as client:
        _start(client, path, {"thread_id": thread_id})
        claim = _decision(client, path, thread_id, llm)
        decision = claim["decision"]
        if claim["status"] == "decided" and decision["outcome"] == "approve":
            claim["payment"] = _pay(client, path, decision["payout_cents"])
        return claim
