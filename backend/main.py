"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend.db import ensure_db, get_db

INSTRUCTIONS = Path(__file__).parent / "instructions.md"

Db = Annotated[sqlite3.Connection, Depends(get_db)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    """Create and seed the database on first start."""
    ensure_db()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def find(db: sqlite3.Connection, sql: str, key: str) -> sqlite3.Row:
    """Fetch one row by its id, or raise 404."""
    row = db.execute(sql, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{key} not found")
    return row


def claim_view(db: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim with its status, decision, sign-off and payment."""
    row = find(db, "SELECT * FROM claims WHERE claim_id = ?", claim_id)
    decision = db.execute(
        """
        SELECT d.*, json_extract(h.data, '$.name') AS handler_name
        FROM decisions d LEFT JOIN handlers h ON h.handler_id = d.signed_off_by
        WHERE d.claim_id = ?
        """,
        (claim_id,),
    ).fetchone()
    payment = db.execute(
        "SELECT amount, paid_at FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    view: dict[str, Any] = {
        **json.loads(row["data"]),
        "status": row["status"],
        "decision": None,
        "sign_off": None,
        "payment": None if payment is None else dict(payment),
    }
    if decision is not None:
        view["decision"] = {
            "decision": decision["decision"],
            "payout": decision["payout"],
            "reason": decision["reason"],
            "policy_section": decision["policy_section"],
            "decided_at": decision["decided_at"],
        }
    if decision is not None and decision["signed_off_by"] is not None:
        view["sign_off"] = {
            "handler_id": decision["signed_off_by"],
            "handler_name": decision["handler_name"],
            "signed_off_at": decision["signed_off_at"],
        }
    return view


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(db: Db) -> list[dict[str, Any]]:
    """List the claims queue in order, with each claim's status and decision."""
    rows = db.execute(
        """
        SELECT c.claim_id, c.status, c.data,
               json_extract(cu.data, '$.name') AS claimant,
               d.decision, d.payout
        FROM claims c
        JOIN customers cu ON cu.customer_id = c.customer_id
        LEFT JOIN decisions d ON d.claim_id = c.claim_id
        ORDER BY c.position
        """
    ).fetchall()
    queue = []
    for row in rows:
        data = json.loads(row["data"])
        queue.append(
            {
                "claim_id": row["claim_id"],
                "claimant": row["claimant"],
                "claim_type": data["claim_type"],
                "summary": data["summary"],
                "submitted_on": data["submitted_on"],
                "amount_claimed": data["amount_claimed"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": row["payout"],
            }
        )
    return queue


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, db: Db) -> dict[str, Any]:
    """Get a claim in full: the story, items, documents, status and decision."""
    return claim_view(db, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Db) -> dict[str, Any]:
    """Get a policy with its plan's limits and the details of its add-ons."""
    policy = json.loads(
        find(db, "SELECT data FROM policies WHERE policy_id = ?", policy_id)["data"]
    )
    plan = find(db, "SELECT data FROM plans WHERE plan = ?", policy["plan"])
    add_ons = [
        json.loads(
            find(db, "SELECT data FROM add_ons WHERE add_on = ?", add_on)["data"]
        )
        for add_on in policy["add_ons"]
    ]
    return {
        **policy,
        "plan_details": json.loads(plan["data"]),
        "add_on_details": add_ons,
    }


@app.get("/api/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Db) -> dict[str, Any]:
    """Get a customer's earlier claims, without their contact details."""
    customer = json.loads(
        find(db, "SELECT data FROM customers WHERE customer_id = ?", customer_id)[
            "data"
        ]
    )
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "customer_since": customer["customer_since"],
        "previous_claims": customer["previous_claims"],
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording(db: Db) -> dict[str, str]:
    """Get the policy wording, the contract with the customer, as Markdown."""
    row = find(db, "SELECT content FROM documents WHERE name = ?", "policy_wording")
    return {"content": row["content"]}


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the UnderCover Agent's instructions, as Markdown."""
    return {"content": INSTRUCTIONS.read_text(encoding="utf-8")}


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(db: Db) -> list[dict[str, Any]]:
    """List the claims handlers."""
    rows = db.execute("SELECT data FROM handlers ORDER BY handler_id").fetchall()
    return [json.loads(row["data"]) for row in rows]
