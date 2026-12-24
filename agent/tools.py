"""The claim agent's model-facing app and context tools."""

from dataclasses import dataclass
from typing import Annotated, Any, Literal

from langchain.tools import ToolException, ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command
from pydantic import StringConstraints

from agent.json_text import as_json
from agent.memory import search_customer_memory
from agent.routes import Route, Target

Query = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
DocumentName = Literal["policy_wording", "claims_manual"]
RecordName = Literal["claim", "policy", "previous_claim"]
PlanName = Literal["economy", "premium", "first"]
Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]


@dataclass
class ClaimContext:
    """The claim, its associated customer and policy, and its call route."""

    claim_id: str
    policy_id: str
    customer_id: str
    route: Route
    decided_by: str = "UnderCover Agent"


def on_app(runtime: ToolRuntime[ClaimContext], operation: str, **inputs: Any) -> Any:
    """Call an app operation on the claim agent's configured route."""
    return runtime.context.route.call(Target.APP, operation, inputs)


def on_context(
    runtime: ToolRuntime[ClaimContext], operation: str, **inputs: Any
) -> Any:
    """Call a context layer operation on the claim agent's configured route."""
    return runtime.context.route.call(Target.CONTEXT, operation, inputs)


@tool
def get_claim(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get your claim's story, items, documents and current status."""
    claim = on_app(runtime, "get_claim", claim_id=runtime.context.claim_id)
    claim.pop("policy_wording", None)
    return as_json(claim)


@tool
def get_policy(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get your claim's policy, plan, trip and travelers."""
    return as_json(on_app(runtime, "get_policy", policy_id=runtime.context.policy_id))


@tool
def get_claim_history(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get this customer's claim history and outcomes."""
    return as_json(
        on_app(
            runtime,
            "get_claim_history",
            customer_id=runtime.context.customer_id,
        )
    )


def looked_up(
    answer: dict[str, Any], what: str
) -> tuple[str, tuple[str, str, list[dict[str, str]]]]:
    """Return a context answer and its file provenance as a step artifact."""
    return as_json(answer), ("lookup", what, answer.get("sources", []))


@tool(response_format="content_and_artifact")
def lookup_term(term: str, runtime: ToolRuntime[ClaimContext]):
    """Look up a term defined by the policy wording."""
    return looked_up(on_context(runtime, "lookup_term", term=term), f'Term "{term}"')


@tool(response_format="content_and_artifact")
def describe_fields(record: RecordName, runtime: ToolRuntime[ClaimContext]):
    """Describe a claim, policy or previous claim field."""
    return looked_up(
        on_context(runtime, "describe_fields", record=record),
        f"Fields of a {record.replace('_', ' ')}",
    )


@tool(response_format="content_and_artifact")
def get_plan(plan: PlanName, runtime: ToolRuntime[ClaimContext]):
    """Get a plan's limits, waiting periods, deductible and add-ons."""
    return looked_up(on_context(runtime, "get_plan", plan=plan), f"Plan: {plan}")


@tool(response_format="content_and_artifact")
def get_claim_rules(runtime: ToolRuntime[ClaimContext]):
    """Get the claim rules used by claims operations."""
    return looked_up(on_context(runtime, "get_claim_rules"), "The claim rules")


@tool(response_format="content_and_artifact")
def search_reference_data(query: Query, runtime: ToolRuntime[ClaimContext]):
    """Find outside facts containing every word of the query."""
    return looked_up(
        on_context(runtime, "search_reference_data", query=query),
        f'Reference data: "{query}"',
    )


@tool(response_format="content_and_artifact")
def search_documents(query: Query, runtime: ToolRuntime[ClaimContext]):
    """Find sections of the policy wording and claims manual."""
    return looked_up(
        on_context(runtime, "search_documents", query=query),
        f'Documents: "{query}"',
    )


@tool(response_format="content_and_artifact")
def read_section(
    document: DocumentName, number: int, runtime: ToolRuntime[ClaimContext]
):
    """Read one section of the policy wording or claims manual."""
    answer = on_context(runtime, "read_section", document=document, number=number)
    return looked_up(
        answer,
        f"{answer.get('document_title', document)}, section {number}: "
        f"{answer.get('title', '')}",
    )


@tool(response_format="content_and_artifact")
def search_memory(
    query: Query, runtime: ToolRuntime[ClaimContext]
) -> tuple[str, tuple[str, str, list[str]]]:
    """Search earlier claim notes for this customer."""
    store = runtime.store
    if store is None:
        raise ToolException("Customer memory is not configured.")
    try:
        memories = search_customer_memory(
            store,
            runtime.context.customer_id,
            runtime.context.claim_id,
            query,
        )
    except Exception as error:
        raise ToolException(f"Customer memory search failed: {error}") from error
    return as_json({"memories": memories}), ("memory_search", query, memories)


@tool
def calculate_payout(
    benefit: Benefit,
    lines: list[dict[str, Any]],
    paid_by_others: float,
    runtime: ToolRuntime[ClaimContext],
) -> str:
    """Calculate an approved payout under UnderCover's rules."""
    result = on_app(
        runtime,
        "calculate_payout",
        claim_id=runtime.context.claim_id,
        benefit=benefit,
        lines=lines,
        paid_by_others=paid_by_others,
    )
    return as_json(result)


@tool
def record_decision(
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    section: str,
    reason: str,
    runtime: ToolRuntime[ClaimContext],
) -> Command:
    """Record the decision on your claim and finish your review."""
    claim = on_app(
        runtime,
        "record_decision",
        claim_id=runtime.context.claim_id,
        decision=decision,
        payout=payout,
        section=section,
        reason=reason,
        decided_by=runtime.context.decided_by,
    )
    message = ToolMessage(as_json(claim), tool_call_id=runtime.tool_call_id)
    return Command(
        update={
            "messages": [message],
            "decision": claim["decision"],
            "status": claim["status"],
        }
    )


APP_TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    calculate_payout,
    record_decision,
]
CONTEXT_TOOLS = [
    lookup_term,
    describe_fields,
    get_plan,
    get_claim_rules,
    search_reference_data,
    search_documents,
    read_section,
]
CLAIM_TOOLS = APP_TOOLS + CONTEXT_TOOLS
TARGETS = {item.name: Target.APP for item in APP_TOOLS} | {
    item.name: Target.CONTEXT for item in CONTEXT_TOOLS
}
