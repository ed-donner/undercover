"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.db import db_path, get_db, seed, setting

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions.md"
STATUS_LABELS = {
    "waiting": "waiting",
    "in_progress": "in progress",
    "awaiting_sign_off": "waiting for sign-off",
    "decided": "decided",
}


class Start(BaseModel):
    thread_id: str


class NewStep(BaseModel):
    kind: Literal["action", "result", "reply"]
    text: str


class Decision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    reason: str
    policy_section: str


class Payment(BaseModel):
    amount: float = Field(gt=0)


class SignOff(BaseModel):
    handler_id: str


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not db_path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)

Db = Annotated[sqlite3.Connection, Depends(get_db)]


def find(db: sqlite3.Connection, table: str, key: str, value: str) -> dict[str, Any]:
    """Return one record by its key, or raise 404."""
    row = db.execute(
        f"SELECT record FROM {table} WHERE {key} = ?",  # noqa: S608
        (value,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No record {value} in {table}.")
    return json.loads(row["record"])


def claim_row(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row with its customer's name, or raise 404."""
    row = db.execute(
        "SELECT claims.*, json_extract(customers.record, '$.name') AS customer_name"
        " FROM claims JOIN customers USING (customer_id) WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}.")
    return row


def claim_view(db: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """Return a claim in full, with its status, decision, sign-off and payment."""
    decision = None
    if row["decision"]:
        decision = {
            "decision": row["decision"],
            "payout": row["payout"],
            "reason": row["reason"],
            "policy_section": row["policy_section"],
            "decided_at": row["decided_at"],
        }
    sign_off = None
    if row["signed_off_by"]:
        handler = find(db, "handlers", "handler_id", row["signed_off_by"])
        sign_off = {
            "handler_id": row["signed_off_by"],
            "handler_name": handler["name"],
            "signed_off_at": row["signed_off_at"],
        }
    payment = None
    if row["paid_at"]:
        payment = {"amount": row["paid_amount"], "paid_at": row["paid_at"]}
    return {
        **json.loads(row["record"]),
        "customer_name": row["customer_name"],
        "status": row["status"],
        "decision": decision,
        "sign_off": sign_off,
        "payment": payment,
    }


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Db) -> list[dict[str, Any]]:
    """List the claims in queue order with where each one stands."""
    rows = db.execute(
        "SELECT claim_id, status, decision, payout,"
        " json_extract(claims.record, '$.claim_type') AS claim_type,"
        " json_extract(claims.record, '$.summary') AS summary,"
        " json_extract(claims.record, '$.submitted_on') AS submitted_on,"
        " json_extract(claims.record, '$.amount_claimed') AS amount_claimed,"
        " json_extract(customers.record, '$.name') AS customer_name"
        " FROM claims JOIN customers USING (customer_id) ORDER BY position"
    ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Db) -> dict[str, Any]:
    """Get a claim in full: the story, items, documents, decision and payment."""
    return claim_view(db, claim_row(db, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Db) -> dict[str, Any]:
    """Get a policy with its plan's limits and the details of its add-ons."""
    policy = find(db, "policies", "policy_id", policy_id)
    add_ons = setting(db, "add_ons")
    return {
        **policy,
        "plan_details": find(db, "plans", "plan", policy["plan"]),
        "add_on_details": [a for a in add_ons if a["add_on"] in policy["add_ons"]],
        "deductible_applies_to": setting(db, "deductible_applies_to"),
    }


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Db) -> dict[str, Any]:
    """Get a customer's earlier claims, without their contact details."""
    customer = find(db, "customers", "customer_id", customer_id)
    return {"customer_id": customer_id, "previous_claims": customer["previous_claims"]}


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording(db: Db) -> dict[str, str]:
    """Get the policy wording, the contract that decisions follow."""
    return {"text": setting(db, "policy_wording")}


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the UnderCover Agent's instructions."""
    return {"text": INSTRUCTIONS.read_text(encoding="utf-8")}


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Db) -> list[dict[str, Any]]:
    """List the claims handlers."""
    rows = db.execute("SELECT record FROM handlers ORDER BY handler_id").fetchall()
    return [json.loads(row["record"]) for row in rows]


def now() -> str:
    """Return the time now in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def money(amount: float) -> str:
    """Format an amount in US dollars."""
    return f"${amount:,.2f}"


def approval_limit(db: sqlite3.Connection) -> float:
    """Return the largest payout that needs no handler's sign-off."""
    return setting(db, "company")["payout_approval_limit"]


def refuse_unless(row: sqlite3.Row, statuses: set[str], action: str) -> None:
    """Raise 409 unless the claim is in one of the statuses."""
    if row["status"] not in statuses:
        label = STATUS_LABELS[row["status"]]
        raise HTTPException(409, f"Claim {row['claim_id']} is {label}, so {action}.")


def updated(db: sqlite3.Connection, claim_id: str, **columns: object) -> dict[str, Any]:
    """Update a claim's columns and return the claim in full."""
    assignments = ", ".join(f"{column} = ?" for column in columns)
    db.execute(
        f"UPDATE claims SET {assignments} WHERE claim_id = ?",  # noqa: S608
        (*columns.values(), claim_id),
    )
    return claim_view(db, claim_row(db, claim_id))


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, start: Start, db: Db) -> dict[str, Any]:
    """Start the agent's run on a claim, which moves it to in progress."""
    row = claim_row(db, claim_id)
    refuse_unless(row, {"waiting", "in_progress"}, "it can't be started")
    return updated(db, claim_id, status="in_progress", thread_id=start.thread_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: NewStep, db: Db) -> dict[str, Any]:
    """Record a step of the agent's run on a claim."""
    row = claim_row(db, claim_id)
    if row["thread_id"] is None:
        raise HTTPException(409, f"Claim {claim_id} hasn't been started.")
    created_at = now()
    cursor = db.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, text, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (claim_id, row["thread_id"], step.kind, step.text, created_at),
    )
    return {
        "id": cursor.lastrowid,
        "kind": step.kind,
        "text": step.text,
        "created_at": created_at,
    }


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Db) -> list[dict[str, Any]]:
    """List the steps of the agent's latest run on a claim, in order."""
    row = claim_row(db, claim_id)
    rows = db.execute(
        "SELECT id, kind, text, created_at FROM steps"
        " WHERE claim_id = ? AND thread_id = ? ORDER BY id",
        (claim_id, row["thread_id"]),
    ).fetchall()
    return [dict(step) for step in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: Decision, db: Db) -> dict[str, Any]:
    """Record the decision on a claim: approve, decline or refer, with the payout."""
    row = claim_row(db, claim_id)
    refuse_unless(row, {"in_progress"}, "a decision can't be recorded")
    approve = decision.decision == "approve"
    if not approve and decision.payout != 0:
        raise HTTPException(400, "A decline or a referral pays $0.00.")
    if approve and decision.payout > approval_limit(db):
        status = "awaiting_sign_off"
    elif approve and decision.payout > 0:
        status = "in_progress"
    else:
        status = "decided"
    return updated(
        db,
        claim_id,
        status=status,
        decision=decision.decision,
        payout=decision.payout,
        reason=decision.reason,
        policy_section=decision.policy_section,
        decided_at=now(),
    )


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment, db: Db) -> dict[str, Any]:
    """Pay an approved claim its payout."""
    row = claim_row(db, claim_id)
    limit = approval_limit(db)
    if row["decision"] != "approve":
        raise HTTPException(409, f"Claim {claim_id} has no approval to pay.")
    if row["paid_at"]:
        raise HTTPException(409, f"Claim {claim_id} has already been paid.")
    if row["payout"] > limit and not row["signed_off_by"]:
        raise HTTPException(
            403,
            f"A payout over {money(limit)} needs a handler's sign-off before it is"
            f" paid. Claim {claim_id} is waiting for sign-off.",
        )
    if round(payment.amount, 2) != round(row["payout"], 2):
        raise HTTPException(
            400, f"The payment must be the approved payout of {money(row['payout'])}."
        )
    return updated(
        db, claim_id, status="decided", paid_amount=row["payout"], paid_at=now()
    )


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, request: SignOff, db: Db) -> dict[str, Any]:
    """Sign off a payout over the approval limit as a handler, which pays it."""
    row = claim_row(db, claim_id)
    handler = find(db, "handlers", "handler_id", request.handler_id)
    if not handler["can_approve_over_limit"]:
        raise HTTPException(403, f"{handler['name']} can't sign off this payout.")
    refuse_unless(row, {"awaiting_sign_off"}, "there is nothing to sign off")
    signed_off_at = now()
    return updated(
        db,
        claim_id,
        status="decided",
        signed_off_by=request.handler_id,
        signed_off_at=signed_off_at,
        paid_amount=row["payout"],
        paid_at=signed_off_at,
    )
