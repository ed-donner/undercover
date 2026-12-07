"""The UnderCover backend."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException

from backend import db

app = FastAPI(title="UnderCover")

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions.md"


def record(conn: sqlite3.Connection, kind: str, key: str) -> dict[str, Any]:
    """Return one stored record or raise a 404."""
    row = conn.execute(
        "SELECT data FROM records WHERE kind = ? AND key = ?", (kind, key)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No {kind} {key}")
    return json.loads(row["data"])


def claim_row(conn: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return one claim row or raise a 404."""
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


def claim_view(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """Return a claim with its state and decision."""
    return {
        **json.loads(row["data"]),
        "state": row["state"],
        "decision": json.loads(row["decision"]) if row["decision"] else None,
        "signed_off_by": row["signed_off_by"],
    }


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List every claim in queue order with its state and decision."""
    conn = db.connect()
    summaries = []
    for row in conn.execute("SELECT * FROM claims ORDER BY claim_id"):
        claim = claim_view(conn, row)
        customer = record(conn, "customer", claim["customer_id"])
        summaries.append(
            {
                "claim_id": claim["claim_id"],
                "claim_type": claim["claim_type"],
                "summary": claim["summary"],
                "customer_name": customer["name"],
                "submitted_on": claim["submitted_on"],
                "amount_claimed": claim["amount_claimed"],
                "state": claim["state"],
                "decision": claim["decision"],
            }
        )
    return summaries


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full, with its state and decision."""
    conn = db.connect()
    return claim_view(conn, claim_row(conn, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get one policy."""
    return record(db.connect(), "policy", policy_id)


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str) -> dict[str, Any]:
    """Get one customer with their claim history."""
    return record(db.connect(), "customer", customer_id)


@app.get("/api/plans/{plan}", operation_id="get_plan")
def get_plan(plan: str) -> dict[str, Any]:
    """Get the limits, waiting periods and deductible of one plan."""
    return record(db.connect(), "plan", plan)


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    rows = db.connect().execute("SELECT data FROM records WHERE kind = 'handler'")
    return [json.loads(row["data"]) for row in rows]


@app.get("/api/settings", operation_id="get_settings")
def get_settings() -> dict[str, Any]:
    """Get the company settings, including the payout approval limit."""
    return db.load("company.json")


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Get the text of the policy wording."""
    return {"text": (db.DATA / "policy_wording.md").read_text()}


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the agent's instructions."""
    return {"text": INSTRUCTIONS.read_text()}
