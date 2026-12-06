"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend.db import db_path, get_db, seed, setting

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions.md"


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
