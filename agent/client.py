"""Shared HTTP client, model factory, and step logger for UnderCover agents."""

import os
from contextvars import ContextVar
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "gemini-2.5-flash"
MAX_DETAIL_CHARS = 500
CLIENT_ERROR_MIN = 400
CLIENT_ERROR_MAX = 500
REQUEST_TIMEOUT_SECONDS = 120
MODEL_MAX_RETRIES = 5

active_claim_id: ContextVar[str | None] = ContextVar("active_claim_id", default=None)


def backend() -> httpx.Client:
    """Return an HTTP client pointing at the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def error_detail(response: httpx.Response) -> str:
    """Extract a readable error message from an HTTP error response."""
    body = response.json() if response.content else {}
    detail = (
        body.get("detail", response.text) if isinstance(body, dict) else response.text
    )
    return f"Error {response.status_code}: {detail}"


def api_call(method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
    """Call the backend API and return parsed JSON or a 4xx error message."""
    with backend() as client:
        response = client.request(method, path, json=payload)
    if CLIENT_ERROR_MIN <= response.status_code < CLIENT_ERROR_MAX:
        return error_detail(response)
    response.raise_for_status()
    return response.json()


def post_step(claim_id: str, step_type: str, summary: str, detail: str) -> None:
    """Append one agent activity step to a claim."""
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


def fetch_instructions() -> dict[str, Any]:
    """Fetch read-only queue and claim instructions from the backend."""
    with backend() as client:
        response = client.get("/api/agent/instructions")
    response.raise_for_status()
    return dict(response.json())


class StepRecorder(BaseCallbackHandler):
    """Record tool calls to the backend while the claim helper works."""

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
        post_step(self.claim_id, "tool", f"Calling {name}", input_str)

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        """Log the completion of a tool call."""
        post_step(self.claim_id, "result", "Tool completed", str(output))


def model() -> BaseChatModel:
    """Return Gemini by default, or the model configured via MODEL_NAME."""
    name = os.getenv("MODEL_NAME") or DEFAULT_MODEL
    if name.startswith("gemini"):
        key = (
            os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
            or os.environ["GEMINI_API_KEY"]
        )
        return ChatGoogleGenerativeAI(
            model=name,
            google_api_key=key,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=MODEL_MAX_RETRIES,
        )
    return ChatOpenAI(
        model=name,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort="low" if name == "deepseek/deepseek-v4.1-flash" else None,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MODEL_MAX_RETRIES,
    )
