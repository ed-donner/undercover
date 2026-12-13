"""The UnderCover Agent."""

import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import ToolException, tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8001"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MODEL_TIMEOUT = 120
RETRY_DELAY = 2.0
CLAIM_MODEL_CALLS = 30


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend API and return its JSON, raising on an error."""
    with backend() as client:
        response = client.request(method, path, json=body)
    if response.is_error:
        raise ToolException(f"{response.status_code}: {response.json()['detail']}")
    return response.json()


@tool
def get_claim(claim_id: str) -> Any:
    """Get a claim: the story, items, documents and amount claimed."""
    return call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> Any:
    """Get a policy: plan, add-ons, trip dates and travelers."""
    return call("GET", f"/api/policies/{policy_id}")


@tool
def get_plan(plan: str) -> Any:
    """Get a plan's limits, waiting periods and deductible."""
    return call("GET", f"/api/plans/{plan}")


@tool
def get_customer(customer_id: str) -> Any:
    """Get a customer and their claim history."""
    return call("GET", f"/api/customers/{customer_id}")


@tool
def list_sections(document: Literal["policy-wording", "claims-manual"]) -> Any:
    """List the numbered sections of the policy wording or the claims manual."""
    return call("GET", f"/api/documents/{document}/sections")


@tool
def read_section(
    document: Literal["policy-wording", "claims-manual"], section: str
) -> str:
    """Read one section, by its number, of the policy wording or claims manual."""
    found = call("GET", f"/api/documents/{document}/sections/{section}")
    heading = f"{found['document']}, {found['number']}. {found['title']}"
    return f"{heading}\n\n{found['text']}"


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    explanation: str,
    policy_section: str,
) -> Any:
    """Record the decision, with the payout in dollars and the reasons."""
    body = {
        "decision": decision,
        "payout": payout,
        "explanation": explanation,
        "policy_section": policy_section,
    }
    return call("POST", f"/api/claims/{claim_id}/decision", body)


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay the approved payout in dollars. Refused until any needed sign-off."""
    with backend() as client:
        response = client.post(
            f"/api/claims/{claim_id}/payment", json={"amount": amount}
        )
    if response.is_success:
        return f"Paid ${amount:,.2f}"
    return f"Refused: {response.json()['detail']}"


TOOLS = [
    get_claim,
    get_policy,
    get_plan,
    get_customer,
    list_sections,
    read_section,
    record_decision,
    pay_claim,
]


for each_tool in TOOLS:
    each_tool.handle_tool_error = True


class StepRecorder(BaseCallbackHandler):
    """Posts each tool call to the backend so the dashboard can show it."""

    def __init__(self, claim_id: str) -> None:
        self.claim_id = claim_id

    def on_tool_start(
        self, serialized: dict[str, Any], input_str: str, **kwargs: Any
    ) -> None:
        if serialized["name"] != "read_section":
            post_step(self.claim_id, "tool", f"{serialized['name']} {input_str}"[:600])

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        if kwargs["name"] == "read_section":
            text = str(getattr(output, "content", output))
            kind = "tool" if getattr(output, "status", "") == "error" else "read"
            post_step(self.claim_id, kind, text.splitlines()[0][:600])


def post_step(claim_id: str, kind: str, text: str) -> None:
    """Record one step on a claim."""
    call("POST", f"/api/claims/{claim_id}/steps", {"kind": kind, "text": text})


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=MODEL_TIMEOUT,
    )


def retry() -> ModelRetryMiddleware:
    """Retry failed model calls with backoff, then raise."""
    return ModelRetryMiddleware(
        max_retries=2, initial_delay=RETRY_DELAY, on_failure="error"
    )


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    call("POST", f"/api/claims/{claim_id}/start")
    middleware: list[AgentMiddleware[Any, Any, Any]] = [
        retry(),
        ModelCallLimitMiddleware(run_limit=CLAIM_MODEL_CALLS, exit_behavior="error"),
    ]
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=call("GET", "/api/instructions")["claim"],
        middleware=middleware,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        config={
            "configurable": {"thread_id": thread_id},
            "callbacks": [StepRecorder(claim_id)],
        },
    )
    reply = result["messages"][-1].text
    post_step(claim_id, "reply", reply)
    return reply
