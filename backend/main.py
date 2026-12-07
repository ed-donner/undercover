"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend import db

app = FastAPI(title="UnderCover")

INSTRUCTIONS = Path(__file__).resolve().parent / "instructions.md"


def get_conn() -> Iterator[sqlite3.Connection]:
    """Open the database for one request."""
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


class Decision(BaseModel):
    """The agent's decision on a claim."""

    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    explanation: str
    policy_section: str


class Step(BaseModel):
    """One thing the agent did while working a claim."""

    kind: Literal["tool", "reply"]
    text: str


class SignOff(BaseModel):
    """A handler's sign-off of a payout over the approval limit."""

    handler_id: str


class Payment(BaseModel):
    """A payment of a claim's payout."""

    amount: float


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


def claim_view(row: sqlite3.Row) -> dict[str, Any]:
    """Return a claim with its state and decision."""
    return {
        **json.loads(row["data"]),
        "state": row["state"],
        "decision": json.loads(row["decision"]) if row["decision"] else None,
        "signed_off_by": row["signed_off_by"],
    }


def approval_limit() -> float:
    """Return the payout above which a handler must sign off."""
    return db.load("company.json")["payout_approval_limit"]


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(conn: Conn) -> list[dict[str, Any]]:
    """List every claim in queue order with its state and decision."""
    customers = {
        row["key"]: json.loads(row["data"])["name"]
        for row in conn.execute("SELECT * FROM records WHERE kind = 'customer'")
    }
    summaries = []
    for row in conn.execute("SELECT * FROM claims ORDER BY claim_id"):
        claim = claim_view(row)
        summaries.append(
            {
                "claim_id": claim["claim_id"],
                "claim_type": claim["claim_type"],
                "summary": claim["summary"],
                "customer_name": customers[claim["customer_id"]],
                "submitted_on": claim["submitted_on"],
                "amount_claimed": claim["amount_claimed"],
                "state": claim["state"],
                "decision": claim["decision"],
            }
        )
    return summaries


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, conn: Conn) -> dict[str, Any]:
    """Get one claim in full, with its state, decision, steps and payment."""
    claim = claim_view(claim_row(conn, claim_id))
    steps = conn.execute(
        "SELECT kind, text FROM steps WHERE claim_id = ? ORDER BY id", (claim_id,)
    )
    payment = conn.execute(
        "SELECT amount FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return {
        **claim,
        "steps": [dict(step) for step in steps],
        "paid": payment["amount"] if payment else None,
    }


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, conn: Conn) -> dict[str, Any]:
    """Get one policy."""
    return record(conn, "policy", policy_id)


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str, conn: Conn) -> dict[str, Any]:
    """Get one customer with their claim history."""
    return record(conn, "customer", customer_id)


@app.get("/api/plans/{plan}", operation_id="get_plan")
def get_plan(plan: str, conn: Conn) -> dict[str, Any]:
    """Get the limits, waiting periods and deductible of one plan."""
    return record(conn, "plan", plan)


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(conn: Conn) -> list[dict[str, Any]]:
    """List the claims handlers."""
    rows = conn.execute("SELECT data FROM records WHERE kind = 'handler'")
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


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, conn: Conn) -> dict[str, str]:
    """Mark a waiting claim as in progress."""
    if claim_row(conn, claim_id)["state"] != "waiting":
        raise HTTPException(409, f"Claim {claim_id} is not waiting")
    conn.execute(
        "UPDATE claims SET state = 'in_progress' WHERE claim_id = ?", (claim_id,)
    )
    conn.commit()
    return {"state": "in_progress"}


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, body: Decision, conn: Conn) -> dict[str, str]:
    """Record the decision on a claim that is in progress."""
    claim = claim_view(claim_row(conn, claim_id))
    if claim["state"] != "in_progress":
        raise HTTPException(409, f"Claim {claim_id} is not in progress")
    if body.decision == "approve" and body.payout == 0:
        raise HTTPException(409, "An approval needs a payout above zero")
    if body.decision != "approve" and body.payout != 0:
        raise HTTPException(409, "Only an approval has a payout")
    if body.payout > claim["amount_claimed"]:
        raise HTTPException(409, "The payout is more than the amount claimed")
    needs_sign_off = body.decision == "approve" and body.payout > approval_limit()
    state = "awaiting_sign_off" if needs_sign_off else "decided"
    conn.execute(
        "UPDATE claims SET state = ?, decision = ? WHERE claim_id = ?",
        (state, body.model_dump_json(), claim_id),
    )
    conn.commit()
    return {"state": state}


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, body: Step, conn: Conn) -> dict[str, str]:
    """Record one step the agent took on a claim."""
    claim_row(conn, claim_id)
    conn.execute(
        "INSERT INTO steps (claim_id, kind, text) VALUES (?, ?, ?)",
        (claim_id, body.kind, body.text),
    )
    conn.commit()
    return {"status": "recorded"}


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, body: SignOff, conn: Conn) -> dict[str, str]:
    """Record a handler's sign-off of a payout over the approval limit."""
    row = claim_row(conn, claim_id)
    handler = record(conn, "handler", body.handler_id)
    if row["state"] != "awaiting_sign_off" or row["signed_off_by"]:
        raise HTTPException(409, f"Claim {claim_id} is not waiting for sign-off")
    if not handler["can_approve_over_limit"]:
        raise HTTPException(409, f"{handler['name']} cannot sign off this claim")
    conn.execute(
        "UPDATE claims SET signed_off_by = ? WHERE claim_id = ?",
        (body.handler_id, claim_id),
    )
    conn.commit()
    return {"signed_off_by": body.handler_id}


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, body: Payment, conn: Conn) -> dict[str, float]:
    """Pay the approved payout, once, and not before a needed sign-off."""
    claim = claim_view(claim_row(conn, claim_id))
    decision = claim["decision"]
    if decision is None or decision["decision"] != "approve":
        raise HTTPException(409, f"Claim {claim_id} has no approved payout")
    if conn.execute(
        "SELECT 1 FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone():
        raise HTTPException(409, f"Claim {claim_id} is already paid")
    if round(body.amount, 2) != round(decision["payout"], 2):
        raise HTTPException(409, f"The payout is ${decision['payout']:,.2f}")
    if decision["payout"] > approval_limit() and not claim["signed_off_by"]:
        raise HTTPException(409, "The payout waits for a handler's sign-off")
    conn.execute("INSERT INTO payments VALUES (?, ?)", (claim_id, body.amount))
    conn.execute("UPDATE claims SET state = 'decided' WHERE claim_id = ?", (claim_id,))
    conn.commit()
    return {"paid": body.amount}
