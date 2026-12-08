"""The UnderCover backend."""

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from backend import claims, documents, records, runs
from backend.claims import ClaimRuleError
from backend.db import connect, get_db
from backend.models import (
    Claim,
    ClaimSummary,
    Failure,
    Finish,
    Instructions,
    NewDecision,
    NewRun,
    NewStep,
    Payment,
    Run,
    Section,
    SectionSummary,
    SignOff,
    StartClaim,
    Step,
    Text,
    Todos,
)
from backend.records import NotFoundError
from backend.seed import seed_if_empty


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed an empty database when the app starts."""
    connection = connect()
    seed_if_empty(connection)
    connection.close()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
Db = Annotated[sqlite3.Connection, Depends(get_db)]


@app.exception_handler(NotFoundError)
def not_found(_: Request, error: NotFoundError) -> JSONResponse:
    """Answer a missing record with 404."""
    return JSONResponse({"detail": str(error)}, status_code=404)


@app.exception_handler(ClaimRuleError)
def rule_broken(_: Request, error: ClaimRuleError) -> JSONResponse:
    """Answer a request that breaks a claims rule with 409."""
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Db) -> list[ClaimSummary]:
    """List the claims queue in order, with each claim's state."""
    return claims.list_claims(db)


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Db) -> Claim:
    """Get one claim in full, with its decision and payment."""
    return claims.get_claim(db, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Db) -> dict[str, Any]:
    """Get a policy with its plan's limits and its add-ons."""
    return records.policy_with_plan(db, policy_id)


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str, db: Db) -> dict[str, Any]:
    """Get a customer with their claim history."""
    return records.get_record(db, "customer", customer_id)


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording(db: Db) -> Text:
    """Get the policy wording as Markdown."""
    return Text(text=records.get_record(db, "text", "policy_wording"))


@app.get("/api/documents/{document}/sections", operation_id="list_sections")
def list_sections(document: str, db: Db) -> list[SectionSummary]:
    """List the numbered sections of the policy wording or the claims manual."""
    return documents.list_sections(db, document)


@app.get("/api/documents/{document}/sections/{number}", operation_id="read_section")
def read_section(document: str, number: str, db: Db) -> Section:
    """Read one section of the policy wording or the claims manual."""
    return documents.read_section(db, document, number)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and working a claim."""
    return Instructions(
        queue=records.instructions("queue"), claim=records.instructions("claim")
    )


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Db) -> list[dict[str, Any]]:
    """List the claims handlers."""
    return records.list_records(db, "handler")


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, start: StartClaim, db: Db) -> Claim:
    """Start work on a waiting claim as part of a run, within the run's cap."""
    return runs.start_claim(db, start.run_id, claim_id)


@app.post("/api/claims/{claim_id}/failure", operation_id="record_failure")
def record_failure(claim_id: str, failure: Failure, db: Db) -> Claim:
    """Record a failed try: back to the queue, or after two left for a handler."""
    return claims.record_failure(db, claim_id, failure)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: NewStep, db: Db) -> Step:
    """Record one step the agent took on a claim."""
    return claims.add_step(db, claim_id, step)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Db) -> list[Step]:
    """List the agent's steps on a claim, in order."""
    return claims.list_steps(db, claim_id)


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: NewDecision, db: Db) -> Claim:
    """Record the decision on a claim in progress."""
    return claims.record_decision(db, claim_id, decision)


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment, db: Db) -> Claim:
    """Pay an approved claim its approved payout."""
    return claims.pay_claim(db, claim_id, payment)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOff, db: Db) -> Claim:
    """Sign off an approval over the limit and release its payment."""
    return claims.sign_off_claim(db, claim_id, sign_off)


@app.post("/api/runs", operation_id="start_run")
def start_run(new_run: NewRun, db: Db) -> Run:
    """Start a run of the agent that may work up to `cap` claims."""
    return runs.start_run(db, new_run.cap)


@app.get("/api/runs/latest", operation_id="get_latest_run")
def get_latest_run(db: Db) -> Run | None:
    """Get the latest run with its to-do list, or null before the first run."""
    return runs.get_latest_run(db)


@app.post("/api/runs/{run_id}/todos", operation_id="set_todos")
def set_todos(run_id: int, todos: Todos, db: Db) -> Run:
    """Replace a run's to-do list."""
    return runs.set_todos(db, run_id, todos.todos)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, finish: Finish, db: Db) -> Run:
    """Record a run's summary and finish it."""
    return runs.finish_run(db, run_id, finish.summary)


@app.get("/api/runs/{run_id}/remaining", operation_id="list_remaining")
def list_remaining(run_id: int, db: Db) -> list[ClaimSummary]:
    """List the waiting claims a run should still work within its cap."""
    return runs.list_remaining(db, run_id)
