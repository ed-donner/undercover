"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.db import get_conn
from backend.mutations import (
    append_step,
    approve_sign_off,
    begin_claim,
    complete_agent_run,
    create_agent_run,
    record_claim_failure,
    save_decision,
    settle_payment,
    update_run_todos,
)
from backend.queries import (
    fetch_agent_instructions,
    fetch_claim,
    fetch_claims,
    fetch_current_run,
    fetch_customer,
    fetch_document_section,
    fetch_document_sections,
    fetch_handlers,
    fetch_policy,
    fetch_policy_wording,
    search_document_sections,
)
from backend.schemas import (
    AgentInstructionsResponse,
    AgentRunResponse,
    ClaimDetail,
    ClaimStep,
    ClaimSummary,
    CurrentRunResponse,
    CustomerRecord,
    DecisionCreate,
    DocName,
    DocumentSearchHit,
    DocumentSearchRequest,
    DocumentSection,
    DocumentSectionSummary,
    FailClaimRequest,
    HandlerRecord,
    PayRequest,
    PolicyRecord,
    PolicyWordingResponse,
    RunCreateRequest,
    RunFinishRequest,
    RunTodosReplaceRequest,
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


@app.get("/api/documents/{doc_name}/sections", operation_id="list_document_sections")
def list_document_sections(doc_name: DocName) -> list[DocumentSectionSummary]:
    """List indexed sections for a guidance document."""
    with get_conn() as conn:
        return fetch_document_sections(conn, doc_name)


@app.get(
    "/api/documents/{doc_name}/sections/{section_id}",
    operation_id="get_document_section",
)
def get_document_section(doc_name: DocName, section_id: str) -> DocumentSection:
    """Return the full text of one guidance document section."""
    with get_conn() as conn:
        return fetch_document_section(conn, doc_name, section_id)


@app.post("/api/documents/search", operation_id="search_documents")
def search_documents(payload: DocumentSearchRequest) -> list[DocumentSearchHit]:
    """Search policy wording and claims manual sections."""
    with get_conn() as conn:
        return search_document_sections(conn, payload.query)


@app.get("/api/agent/instructions", operation_id="get_agent_instructions")
def get_agent_instructions() -> AgentInstructionsResponse:
    """Return the read-only queue and claim instructions."""
    with get_conn() as conn:
        return fetch_agent_instructions(conn)


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[HandlerRecord]:
    """List all claims handlers."""
    with get_conn() as conn:
        return fetch_handlers(conn)


@app.get("/api/runs/current", operation_id="get_current_run")
def get_current_run() -> CurrentRunResponse:
    """Return the latest queue run and its to-do list."""
    with get_conn() as conn:
        return fetch_current_run(conn)


@app.post("/api/runs", operation_id="create_run")
def create_run(payload: RunCreateRequest) -> AgentRunResponse:
    """Start a new queue agent run."""
    with get_conn() as conn:
        return create_agent_run(conn, payload)


@app.put("/api/runs/{run_id}/todos", operation_id="replace_run_todos")
def replace_run_todos(run_id: str, payload: RunTodosReplaceRequest) -> AgentRunResponse:
    """Replace the to-do list for a queue run."""
    with get_conn() as conn:
        return update_run_todos(conn, run_id, payload)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: str, payload: RunFinishRequest) -> AgentRunResponse:
    """Finish a queue run with a handler summary."""
    with get_conn() as conn:
        return complete_agent_run(conn, run_id, payload)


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


@app.post("/api/claims/{claim_id}/fail", operation_id="fail_claim")
def fail_claim(claim_id: str, payload: FailClaimRequest) -> ClaimDetail:
    """Record a failed attempt and requeue or leave for a handler."""
    with get_conn() as conn:
        return record_claim_failure(conn, claim_id, payload)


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
