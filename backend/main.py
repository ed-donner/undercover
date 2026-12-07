"""The UnderCover backend."""

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI

from backend import db, store
from backend.models import (
    Claim,
    ClaimHistory,
    ClaimSummary,
    DecisionRequest,
    Handler,
    Instructions,
    PaymentRequest,
    Policy,
    PolicyWording,
    SignOffRequest,
    Step,
    StepRequest,
)
from backend.seed import DATA, seed

INSTRUCTIONS = Path(__file__).parent / "instructions.md"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if there isn't one yet."""
    if not db.path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)

Db = Annotated[sqlite3.Connection, Depends(db.database, scope="function")]


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(connection: Db) -> list[ClaimSummary]:
    """List every claim in queue order, with where it stands."""
    rows = connection.execute(
        """SELECT claims.*, json_extract(customers.record, '$.name') AS customer_name
        FROM claims JOIN customers USING (customer_id) ORDER BY position"""
    ).fetchall()
    return [ClaimSummary.model_validate(dict(row)) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, connection: Db) -> Claim:
    """Get a claim in full: the story, items, documents and any decision."""
    return store.read_claim(connection, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, connection: Db) -> Policy:
    """Get a policy: its plan, add-ons, trip and travelers."""
    return Policy.model_validate(store.find_record(connection, "policy", policy_id))


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str, connection: Db) -> ClaimHistory:
    """Get a customer's name and earlier claims, without their contact details."""
    record = store.find_record(connection, "customer", customer_id)
    return ClaimHistory.model_validate(record)


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> PolicyWording:
    """Get the policy wording, the contract that decisions follow."""
    return PolicyWording(
        wording=(DATA / "policy_wording.md").read_text(encoding="utf-8")
    )


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions, which it follows on every claim."""
    return Instructions(instructions=INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[Handler]:
    """List the claims handlers who can sign off payouts."""
    rows = connection.execute(
        "SELECT record FROM handlers ORDER BY handler_id"
    ).fetchall()
    return [Handler.model_validate_json(row["record"]) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, connection: Db) -> Claim:
    """Mark a claim as in progress before the agent works it."""
    store.start(connection, claim_id)
    return store.read_claim(connection, claim_id)


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, request: DecisionRequest, connection: Db) -> Claim:
    """Record a decision on a claim in progress: approve, decline or refer."""
    store.decide(connection, claim_id, request)
    return store.read_claim(connection, claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, request: PaymentRequest, connection: Db) -> Claim:
    """Pay an approved claim its payout; over $1,000 needs a handler's sign-off."""
    store.pay(connection, claim_id, request.amount)
    return store.read_claim(connection, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, request: SignOffRequest, connection: Db) -> Claim:
    """Sign off a payout over $1,000 as a handler, which pays it."""
    store.sign_off(connection, claim_id, request.handler_id)
    return store.read_claim(connection, claim_id)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, connection: Db) -> list[Step]:
    """List the agent's steps on a claim, in order."""
    return store.list_steps(connection, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, request: StepRequest, connection: Db) -> Step:
    """Record one step of the agent's work on a claim."""
    return store.add_step(connection, claim_id, request)
