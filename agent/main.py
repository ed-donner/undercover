"""What the UnderCover Agent's two agents share: the backend, the model and steps."""

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT_SECONDS = 60


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


class BackendError(Exception):
    """The backend failed, rather than refused, so the call is worth trying again."""


def refusal(response: httpx.Response) -> str | None:
    """Return the backend's refusal as text the model can read, or None if it agreed.

    A server error raises, so the tool retry middleware can try the call again.
    """
    if response.is_server_error:
        raise BackendError(f"The backend failed with a {response.status_code}.")
    if response.is_client_error:
        return f"Refused: {response.json()['detail']}"
    return None


def model(reasoning: bool = True) -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default.

    With reasoning off, the model answers without thinking first, which suits a
    quick choice such as the detective's: measured on two claims, it took under
    a second and 30 output tokens, where low reasoning effort took 20 to 70
    seconds and 4,000 to 12,000 tokens, for much the same sections. The client
    does not retry; the retry middleware does, so every retry is seen.
    """
    name = os.getenv("MODEL_NAME")
    extra: dict[str, Any] = {"usage": {"include": True}}
    if not reasoning:
        extra["reasoning"] = {"enabled": False}
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort="low" if reasoning and not name else None,
        timeout=MODEL_TIMEOUT_SECONDS,
        max_retries=0,
        extra_body=extra,
    )


@dataclass
class Usage:
    """What an agent's model calls added up to, as the provider reported them."""

    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, message: AIMessage) -> None:
        """Count one reply from the model: its tokens and its billed cost in dollars."""
        tokens = message.usage_metadata or {}
        billed = message.response_metadata.get("token_usage") or {}
        self.model_calls += 1
        self.input_tokens += tokens.get("input_tokens", 0)
        self.output_tokens += tokens.get("output_tokens", 0)
        self.cost_usd += billed.get("cost") or 0.0

    @property
    def tokens(self) -> int:
        """Count the tokens in and out."""
        return self.input_tokens + self.output_tokens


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


def record(
    client: httpx.Client, claim_id: str, thread_id: str, kind: str, text: str
) -> None:
    """Record one step with the backend."""
    client.post(
        f"/api/claims/{claim_id}/steps",
        json={"thread_id": thread_id, "kind": kind, "text": text},
    ).raise_for_status()


def goods_table(register: dict[str, Any]) -> str:
    """Set out the goods types as a table for a system prompt."""
    families = {f["id"]: f["name"] for f in register["families"]}
    rows = [
        f"| {t['id']} | {t['family']} {families[t['family']]} | {t['name']}"
        f" | {t['description']} |"
        for t in register["types"]
    ]
    return "\n".join(
        [
            "# Goods types",
            "",
            "| Id | Family | Name | What it is |",
            "|---|---|---|---|",
            *rows,
        ]
    )


def money(amount: float) -> str:
    """Format dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def now() -> str:
    """Return the time now in UTC, to the millisecond."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")
