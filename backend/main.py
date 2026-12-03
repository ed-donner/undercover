"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException

from backend import db, seed
from backend.models import (
    AddOn,
    Claim,
    ClaimSummary,
    CustomerHistory,
    Decision,
    Handler,
    Health,
    Payment,
    Plan,
    Policy,
    SignOff,
    Text,
)

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions.md"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed an empty database on startup, so a fresh clone works at once."""
    if not db.is_seeded():
        seed.main()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def document(connection: sqlite3.Connection, name: str) -> str:
    """Return one of the seeded documents."""
    return connection.execute(
        "SELECT content FROM documents WHERE name = ?", (name,)
    ).fetchone()[0]


def handlers(connection: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """Return the handlers by id."""
    return {
        handler["handler_id"]: handler
        for handler in json.loads(document(connection, "handlers.json"))
    }


def claim_row(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or 404."""
    row = connection.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Claim {claim_id} not found")
    return row


def to_claim(connection: sqlite3.Connection, row: sqlite3.Row) -> Claim:
    """Build the full claim from its row."""
    decision = sign_off = payment = None
    if row["decision"]:
        decision = Decision(
            decision=row["decision"],
            payout=row["payout"],
            reason=row["reason"],
            policy_section=row["policy_section"],
            decided_at=row["decided_at"],
        )
    if row["signed_off_by"]:
        sign_off = SignOff(
            handler_id=row["signed_off_by"],
            handler_name=handlers(connection)[row["signed_off_by"]]["name"],
            signed_off_at=row["signed_off_at"],
        )
    if row["paid_at"]:
        payment = Payment(amount=row["paid_amount"], paid_at=row["paid_at"])
    return Claim(
        **json.loads(row["data"]) | {"status": row["status"]},
        decision=decision,
        sign_off=sign_off,
        payment=payment,
    )


@app.get("/api/health", operation_id="health")
def health() -> Health:
    """Check that the backend is running."""
    return Health(status="ok")


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List the claims queue in order."""
    with db.connect() as connection:
        rows = connection.execute("SELECT * FROM claims ORDER BY position").fetchall()
    return [
        ClaimSummary(
            **json.loads(row["data"])
            | {"status": row["status"], "decision": row["decision"]},
            payout=row["payout"],
        )
        for row in rows
    ]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get a claim in full, with its decision, sign-off and payment."""
    with db.connect() as connection:
        return to_claim(connection, claim_row(connection, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> Policy:
    """Get a policy with its plan and add-ons."""
    with db.connect() as connection:
        row = connection.execute(
            "SELECT data FROM policies WHERE policy_id = ?", (policy_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, f"Policy {policy_id} not found")
        plans = json.loads(document(connection, "plans.json"))
    policy = json.loads(row["data"])
    plan = next(plan for plan in plans["plans"] if plan["plan"] == policy["plan"])
    add_ons = [
        add_on for add_on in plans["add_ons"] if add_on["add_on"] in policy["add_ons"]
    ]
    return Policy(
        **policy
        | {
            "plan": Plan(**plan, deductible_applies_to=plans["deductible_applies_to"]),
            "add_ons": [AddOn(**add_on) for add_on in add_ons],
        }
    )


@app.get("/api/customers/{customer_id}/history", operation_id="get_customer_history")
def get_customer_history(customer_id: str) -> CustomerHistory:
    """Get a customer's name and earlier claims."""
    with db.connect() as connection:
        row = connection.execute(
            "SELECT data FROM customers WHERE customer_id = ?", (customer_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(404, f"Customer {customer_id} not found")
    customer = json.loads(row["data"])
    return CustomerHistory(
        customer_id=customer["customer_id"],
        name=customer["name"],
        previous_claims=customer["previous_claims"],
    )


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> Text:
    """Get the policy wording as Markdown."""
    with db.connect() as connection:
        return Text(text=document(connection, "policy_wording.md"))


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Text:
    """Get the agent's instructions as Markdown."""
    return Text(text=INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with db.connect() as connection:
        return [Handler(**handler) for handler in handlers(connection).values()]
