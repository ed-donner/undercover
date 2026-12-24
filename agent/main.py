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


def backend() -> httpx.Client:
    """Return a client for the running UnderCover API."""
    return httpx.Client(
        base_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8000"), timeout=30
    )


def model() -> ChatOpenAI:
    """Return the configured OpenRouter model."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Process one waiting claim through backend APIs and return its outcome."""
    with backend() as client:
        start = client.post(
            f"/api/claims/{claim_id}/start", json={"thread_id": thread_id}
        )
        start.raise_for_status()
        try:
            instructions = client.get("/api/instructions")
            instructions.raise_for_status()
            agent = create_agent(
                llm or model(),
                tools=claim_tools(client, claim_id, thread_id),
                system_prompt=instructions.json()["text"],
            )
            for _update in agent.stream(
                {
                    "messages": [
                        {"role": "user", "content": f"Process claim {claim_id}."}
                    ]
                },
                config={
                    "configurable": {"thread_id": thread_id},
                    "recursion_limit": 60,
                },
                stream_mode="updates",
            ):
                pass
            response = client.get(f"/api/claims/{claim_id}")
            response.raise_for_status()
            claim = response.json()
            if claim["decision"] is None:
                raise RuntimeError("Agent finished without recording a decision")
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
                            f"Agent run failed ({type(error).__name__}); "
                            "investigate before continuing."
                        ),
                    },
                )
                failure.raise_for_status()
            raise
