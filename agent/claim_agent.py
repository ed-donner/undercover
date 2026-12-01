"""The claim agent: works one claim from a fresh start and reports back in a line."""

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool, tool

from agent import main

CALL_LIMIT = 12
RETRIES = 2
RETRY_DELAY_SECONDS = 1.0
LONGEST_ERROR = 300
NO_DECISION = "The agent finished without recording a decision."


@dataclass
class Report:
    """How one claim went, in a line for the queue agent, with what it cost."""

    claim_id: str
    line: str = ""
    status: str = ""
    """The claim's state when the claim agent finished, or empty if it never started."""
    usage: main.Usage = field(default_factory=main.Usage)
    seconds: float = 0.0
    cost_eur: float | None = None


def make_tools(client: httpx.Client, claim_id: str, thread_id: str) -> list[BaseTool]:
    """Build the claim agent's tools, all bound to its one claim."""

    @tool
    def read_sections(section_ids: list[str]) -> str:
        """Read sections of the policy wording or the claims manual by id, such as ["W3", "M7.8"]."""  # noqa: E501
        response = client.post(
            f"/api/claims/{claim_id}/sections",
            json={"thread_id": thread_id, "section_ids": section_ids},
        )
        refused = main.refusal(response)
        if refused:
            return refused
        return "\n\n".join(section["text"] for section in response.json()["sections"])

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
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": decision,
                "payout": payout,
                "calculation": calculation,
                "reason": reason,
                "policy_section": policy_section,
            },
        )
        return (
            main.refusal(response)
            or f"Recorded. The claim is {response.json()['status']}."
        )

    @tool
    def pay_claim(amount: float) -> str:
        """Pay this claim the approved payout, in US dollars."""
        response = client.post(f"/api/claims/{claim_id}/pay", json={"amount": amount})
        return main.refusal(response) or f"Paid {main.money(amount)}."

    return [read_sections, record_decision, pay_claim]


def middleware() -> list[AgentMiddleware[Any, Any]]:
    """Retry the model and the backend when they fail, and stop a run going round."""
    return [
        ModelRetryMiddleware(
            max_retries=RETRIES,
            on_failure="error",
            initial_delay=RETRY_DELAY_SECONDS,
        ),
        ToolRetryMiddleware(
            max_retries=RETRIES,
            retry_on=(httpx.TransportError, main.BackendError),
            initial_delay=RETRY_DELAY_SECONDS,
        ),
        ModelCallLimitMiddleware(run_limit=CALL_LIMIT, exit_behavior="error"),
    ]


def first_message(claim_id: str, file: dict[str, Any]) -> str:
    """Give the claim agent its claim's file, with the contents as plain lines."""
    contents = file.pop("contents")
    return (
        f"Decide claim {claim_id}. Its file:\n{json.dumps(file)}\n\n"
        f"Contents of the policy wording (W) and the claims manual (M):\n{contents}"
    )


def work(
    client: httpx.Client, report: Report, thread_id: str, llm: BaseChatModel
) -> None:
    """Run the claim agent, recording each step and counting the model's usage."""
    claim_id = report.claim_id
    instructions = client.get("/api/instructions").raise_for_status().json()["claim"]
    file = client.get(f"/api/claims/{claim_id}/file").raise_for_status().json()
    agent = create_agent(
        llm,
        tools=make_tools(client, claim_id, thread_id),
        system_prompt=instructions,
        middleware=middleware(),
    )
    request = {"messages": [{"role": "user", "content": first_message(claim_id, file)}]}
    # One tool at a time, in the order the model asked, so that a decision and its
    # payment asked for together are recorded before the payment is made.
    in_order = {"max_concurrency": 1}
    for update in agent.stream(request, in_order, stream_mode="updates"):  # type: ignore[arg-type]
        for node in update.values():
            for message in (node or {}).get("messages", []):
                for kind, text in main.describe(message):
                    main.record(client, claim_id, thread_id, kind, text)
                if isinstance(message, AIMessage):
                    report.usage.add(message)


def outcome(claim: dict[str, Any], failure: str) -> str:
    """Say in a line how a claim stands after the claim agent has finished."""
    claim_id = claim["claim_id"]
    decision = claim["decision"]
    if decision is None:
        then = (
            "left for a handler"
            if claim["status"] == "needs_handler"
            else "back in the queue for one more try"
        )
        return f"{claim_id}: failed ({failure}), {then}"
    if decision["decision"] == "approve":
        if claim["payment"]:
            payment = "paid"
        elif claim["status"] == "awaiting_signoff":
            payment = "held for a handler's sign-off"
        else:
            payment = "not paid"
        return f"{claim_id}: approve {main.money(decision['payout'])}, {payment}"
    if decision["decision"] == "refer":
        return f"{claim_id}: refer. {decision['reason']}"
    return f"{claim_id}: decline"


def run_claim(
    claim_id: str, thread_id: str, llm: BaseChatModel | None = None
) -> Report:
    """Work one claim from a fresh start and report how it went.

    A failure is recorded with the backend, which returns the claim to the queue,
    or leaves it for a handler after a second failure, so this never raises for a
    problem with the claim itself.
    """
    report = Report(claim_id)
    with main.backend() as client:
        refused = main.refusal(client.post(f"/api/claims/{claim_id}/start"))
        if refused:
            report.line = f"{claim_id}: not started. {refused}"
            return report
        started_at, clock = main.now(), time.monotonic()
        failure = NO_DECISION
        try:
            work(client, report, thread_id, llm or main.model())
        except Exception as error:  # noqa: BLE001 - any failure goes back to the queue
            failure = f"The run failed: {str(error)[:LONGEST_ERROR]}"
        claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
        if claim["decision"] is None:
            claim = (
                client.post(
                    f"/api/claims/{claim_id}/fail",
                    json={"thread_id": thread_id, "reason": failure},
                )
                .raise_for_status()
                .json()
            )
        report.seconds = time.monotonic() - clock
        recorded = client.post(
            f"/api/claims/{claim_id}/usage",
            json={
                "thread_id": thread_id,
                "started_at": started_at,
                "finished_at": main.now(),
                "seconds": round(report.seconds, 3),
                **asdict(report.usage),
            },
        ).raise_for_status()
        report.cost_eur = recorded.json()["cost_eur"]
    report.line = outcome(claim, failure)
    report.status = claim["status"]
    return report
