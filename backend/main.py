"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.db import get_conn
from backend.queries import (
    fetch_agent_instructions,
    fetch_claim,
    fetch_claims,
    fetch_customer,
    fetch_handlers,
    fetch_policy,
    fetch_policy_wording,
)
from backend.schemas import (
    AgentInstructionsResponse,
    ClaimDetail,
    ClaimSummary,
    CustomerRecord,
    HandlerRecord,
    PolicyRecord,
    PolicyWordingResponse,
)
from backend.seed import ensure_database


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize and seed the database on startup."""
    ensure_database()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List all claims in queue order."""
    with get_conn() as conn:
        return fetch_claims(conn)


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> ClaimDetail:
    """Return full details for one claim."""
    with get_conn() as conn:
        return fetch_claim(conn, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> PolicyRecord:
    """Return a policy record and its plan limits."""
    with get_conn() as conn:
        return fetch_policy(conn, policy_id)


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str) -> CustomerRecord:
    """Return a customer record and prior claim history."""
    with get_conn() as conn:
        return fetch_customer(conn, customer_id)


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> PolicyWordingResponse:
    """Return the active policy wording."""
    with get_conn() as conn:
        return fetch_policy_wording(conn)


@app.get("/api/agent/instructions", operation_id="get_agent_instructions")
def get_agent_instructions() -> AgentInstructionsResponse:
    """Return the read-only agent instructions."""
    with get_conn() as conn:
        return fetch_agent_instructions(conn)


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[HandlerRecord]:
    """List all claims handlers."""
    with get_conn() as conn:
        return fetch_handlers(conn)
