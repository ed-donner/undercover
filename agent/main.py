"""The API-only UnderCover claims agent."""

import os
from contextlib import suppress

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent.tools import claim_tools

load_dotenv()
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


class RetryError(RuntimeError):
    """An actionable retry error that can be printed without model content."""


class ClaimUnavailableError(RuntimeError):
    """Another caller has already reserved the waiting claim."""


def failure_description(error: BaseException) -> str:
    """Describe failures without response bodies, credentials or model content."""
    if isinstance(error, httpx.HTTPStatusError):
        request = error.request
        return (
            f"HTTPStatusError: {request.method} {request.url.path} "
            f"returned HTTP {error.response.status_code}"
        )
    return type(error).__name__


def backend() -> httpx.Client:
    """Return a client for the running UnderCover API."""
    return httpx.Client(
        base_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8000"), timeout=30
    )


def model() -> ChatOpenAI:
    """Return the configured OpenRouter model."""
    name = os.getenv("MODEL_NAME")
    key = os.environ["OPENROUTER_API_KEY"]
    if not key.strip():
        raise ValueError("OPENROUTER_API_KEY must not be empty")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(key),
        reasoning_effort=None if name else "low",
    )


def instructions(client: httpx.Client) -> str:
    response = client.get("/api/instructions")
    response.raise_for_status()
    return response.json()["text"]


def execute(
    client: httpx.Client,
    claim_id: str,
    thread_id: str,
    llm: BaseChatModel | None = None,
    prompt: str | None = None,
) -> str:
    """Execute a reserved attempt and report failures for its owning thread."""
    try:
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        claim = response.json()
        if (
            claim["thread_id"] != thread_id
            or claim["run_failed"]
            or claim["state"] != "in_progress"
            or claim["decision"] is not None
        ):
            raise RuntimeError("Attempt is no longer available for execution")
        agent = create_agent(
            llm or model(),
            tools=claim_tools(client, claim_id, thread_id),
            system_prompt=prompt if prompt is not None else instructions(client),
        )
        for _update in agent.stream(
            {"messages": [{"role": "user", "content": f"Process claim {claim_id}."}]},
            config={"configurable": {"thread_id": thread_id}, "recursion_limit": 60},
            stream_mode="updates",
        ):
            pass
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        claim = response.json()
        if claim["decision"] is None or claim["thread_id"] != thread_id:
            raise RuntimeError("Agent finished without recording its decision")
        decision = claim["decision"]
        return (
            f"{claim_id}: {decision['outcome']}; "
            f"USD {decision['payout']} ({claim['state']})"
        )
    except (Exception, KeyboardInterrupt) as error:
        with suppress(httpx.HTTPError):
            failure = client.post(
                f"/api/claims/{claim_id}/activity",
                json={
                    "thread_id": thread_id,
                    "kind": "run_failure",
                    "summary": (
                        f"Agent run failed ({failure_description(error)}); "
                        "investigate before continuing."
                    ),
                },
            )
            failure.raise_for_status()
        raise


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Process one waiting claim through backend APIs and return its outcome."""
    with backend() as client:
        start = client.post(
            f"/api/claims/{claim_id}/start", json={"thread_id": thread_id}
        )
        if start.status_code == httpx.codes.CONFLICT:
            raise ClaimUnavailableError("Claim is no longer waiting")
        start.raise_for_status()
        return execute(client, claim_id, thread_id, llm)


def run_reserved(
    claim_id: str, thread_id: str, llm: BaseChatModel | None = None
) -> str:
    """Execute a thread already reserved by a backend processing request."""
    with backend() as client:
        return execute(client, claim_id, thread_id, llm)


def reserve_retry(client: httpx.Client, claim_id: str, body: dict[str, str]) -> None:
    uncertain = (
        "Retry reservation result is uncertain; no model was started. "
        "Inspect the current thread and claim activity before continuing."
    )
    try:
        response = client.post(f"/api/claims/{claim_id}/retry", json=body)
    except httpx.RequestError as error:
        raise RetryError(uncertain) from error
    if response.is_server_error:
        raise RetryError(uncertain)
    if response.status_code == httpx.codes.CONFLICT:
        raise RetryError(
            "Retry conflict: the failed attempt is no longer eligible. "
            "Inspect the current thread and claim activity."
        )
    response.raise_for_status()
    try:
        claim = response.json()
        accepted = (
            claim["claim_id"] == claim_id
            and claim["thread_id"] == body["thread_id"]
            and claim["state"] == "in_progress"
            and not claim["run_failed"]
            and claim["decision"] is None
        )
    except (ValueError, KeyError, TypeError) as error:
        raise RetryError(uncertain) from error
    if not accepted:
        raise RetryError(uncertain)


def retry(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Explicitly retry a failed undecided claim with a fresh thread."""
    with backend() as client:
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        claim = response.json()
        activity = client.get(f"/api/claims/{claim_id}/activity")
        activity.raise_for_status()
        current_failure = any(
            event["kind"] == "run_failure" and event["thread_id"] == claim["thread_id"]
            for event in activity.json()
        )
        if (
            claim["state"] != "in_progress"
            or not claim["run_failed"]
            or not current_failure
            or any(
                claim[key] is not None for key in ("decision", "sign_off", "payment")
            )
        ):
            raise RetryError(
                "Claim is not eligible: retry requires a recorded failure "
                "on the current in-progress attempt and no decision."
            )
        try:
            prompt = instructions(client)
            selected_model = llm or model()
        except (KeyError, ValueError, httpx.HTTPError) as error:
            raise RetryError(
                "Retry setup failed; check model configuration and the "
                "backend connection. No new attempt was reserved."
            ) from error
        reserve_retry(
            client,
            claim_id,
            {
                "failed_thread_id": claim["thread_id"],
                "thread_id": thread_id,
            },
        )
        return execute(client, claim_id, thread_id, selected_model, prompt)
