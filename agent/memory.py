"""Customer-scoped long-term memory for claim agents."""

import os
from collections.abc import Sequence
from typing import Any, Protocol
from uuid import uuid4

import boto3
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

MEMORY_ID_ENV = "UNDERCOVER_MEMORY_ID"
MEMORY_LIMIT = 10


class MemoryStore(Protocol):
    """The small store surface used by claim agents and its stand-ins."""

    def put(
        self, namespace: tuple[str, str], key: str, value: dict[str, BaseMessage]
    ) -> None: ...

    def search(
        self,
        namespace_prefix: tuple[str, ...],
        /,
        *,
        query: str | None = None,
        limit: int = 10,
    ) -> Sequence[Any]: ...


def create_memory_store(memory_id: str) -> MemoryStore:
    """Create an AgentCore Memory store using the AWS CLI's active region."""
    from langgraph_checkpoint_aws import AgentCoreMemoryStore  # noqa: PLC0415

    region = boto3.Session().region_name
    options = {"region_name": region} if region else {}
    return AgentCoreMemoryStore(memory_id=memory_id, **options)


def configured_memory_store(evaluation: bool) -> MemoryStore | None:
    """Create customer memory only when configured for a non-evaluation run."""
    memory_id = os.getenv(MEMORY_ID_ENV)
    if not memory_id or evaluation:
        return None
    return create_memory_store(memory_id)


def save_claim_events(
    store: MemoryStore, claim: dict[str, Any]
) -> list[dict[str, str]]:
    """Save only the permitted claim summary and recorded decision fields."""
    customer_id = claim["customer_id"]
    claim_id = claim["claim_id"]
    namespace = (customer_id, claim_id)
    items = "; ".join(
        f"{item.get('description', 'Claimed item')} "
        f"(${float(item.get('amount', 0)):.2f})"
        for item in claim.get("items", [])
    )
    customer_message = HumanMessage(
        content=(
            f"Claim {claim_id}: {claim.get('summary', '')}. "
            f"Benefit: {claim.get('claim_type', '')}. "
            f"Incident: {claim.get('incident_date', '')} at "
            f"{claim.get('incident_location', '')}. Items: {items}."
        )
    )
    decision = claim["decision"]
    agent_message = AIMessage(
        content=(
            f"Decision: {decision['decision']}. Payout: ${decision['payout']:.2f}. "
            f"Section: {decision['section']}. Reason: {decision['reason']}"
        )
    )
    store.put(namespace, str(uuid4()), {"message": customer_message})
    store.put(namespace, str(uuid4()), {"message": agent_message})
    return [
        {"role": "customer", "text": str(customer_message.content)},
        {"role": "agent", "text": str(agent_message.content)},
    ]


def is_current_claim_summary(value: dict[str, Any], claim_id: str) -> bool:
    """Identify an AgentCore summary namespace for the active claim."""
    namespaces = value.get("namespaces", [])
    if isinstance(namespaces, str):
        namespaces = [namespaces]
    for namespace in namespaces:
        if isinstance(namespace, (list, tuple)):
            path = "/" + "/".join(str(part).strip("/") for part in namespace) + "/"
        else:
            path = "/" + str(namespace).strip("/") + "/"
        if f"/claims/{claim_id}/" in path:
            return True
    return False


def search_customer_memory(
    store: MemoryStore, customer_id: str, claim_id: str, query: str
) -> list[str]:
    """Search only this customer's records and omit this claim's summary."""
    items = store.search(("customers", customer_id), query=query, limit=MEMORY_LIMIT)
    memories = []
    for item in items:
        value = item.value
        if is_current_claim_summary(value, claim_id):
            continue
        text = value.get("content") or value.get("text")
        if text:
            memories.append(str(text))
    return memories
