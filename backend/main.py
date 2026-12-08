"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.db import get_conn
from backend.mutations import (
    append_step,
    approve_sign_off,
    begin_claim,
    save_decision,
    settle_payment,
)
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
    ClaimStep,
    ClaimSummary,
    CustomerRecord,
    DecisionCreate,
    HandlerRecord,
    PayRequest,
    PolicyRecord,
    PolicyWordingResponse,
    SignOffRequest,
    StepCreate,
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


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> ClaimDetail:
    """Start processing a claim and mark it in progress."""
    with get_conn() as conn:
        return begin_claim(conn, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, payload: StepCreate) -> ClaimStep:
    """Record one step taken by the agent on a claim."""
    with get_conn() as conn:
        return append_step(conn, claim_id, payload)


@app.post("/api/claims/{claim_id}/decide", operation_id="decide_claim")
def decide_claim(claim_id: str, payload: DecisionCreate) -> ClaimDetail:
    """Save the agent decision and payout for a claim."""
    with get_conn() as conn:
        return save_decision(conn, claim_id, payload)


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(claim_id: str, payload: PayRequest) -> ClaimDetail:
    """Pay an approved claim when sign-off requirements are met."""
    with get_conn() as conn:
        return settle_payment(conn, claim_id, payload)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, payload: SignOffRequest) -> ClaimDetail:
    """Sign off on a claim waiting for handler approval."""
    with get_conn() as conn:
        return approve_sign_off(conn, claim_id, payload)
