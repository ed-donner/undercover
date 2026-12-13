"""The UnderCover backend."""

import json
import sqlite3
from typing import Any

from fastapi import FastAPI, HTTPException, status

from backend import db
from backend.models import (
    AddOn,
    Claim,
    ClaimSummary,
    Customer,
    Decision,
    Handler,
    Payment,
    Plan,
    Policy,
    SignOff,
    Text,
)

app = FastAPI(title="UnderCover")


def reference(conn: sqlite3.Connection, name: str) -> Any:
    """Return a reference record: the plans or the company settings."""
    row = conn.execute(
        "SELECT record FROM reference WHERE name = ?", (name,)
    ).fetchone()
    return json.loads(row["record"])


def claim_row(conn: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or raise 404."""
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No claim {claim_id}")
    return row


def handler_record(conn: sqlite3.Connection, handler_id: str) -> Handler:
    """Return a handler, or raise 404."""
    row = conn.execute(
        "SELECT record FROM handlers WHERE handler_id = ?", (handler_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No handler {handler_id}")
    return Handler.model_validate_json(row["record"])


def load_claim(conn: sqlite3.Connection, claim_id: str) -> Claim:
    """Assemble a claim with its state, decision, sign-off and payment."""
    row = claim_row(conn, claim_id)
    decision = conn.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    sign_off = conn.execute(
        "SELECT * FROM sign_offs WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    payment = conn.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return Claim.model_validate(
        json.loads(row["record"])
        | {
            "state": row["state"],
            "decision": Decision.model_validate(dict(decision)) if decision else None,
            "sign_off": SignOff(
                handler_id=sign_off["handler_id"],
                handler_name=handler_record(conn, sign_off["handler_id"]).name,
                signed_off_at=sign_off["signed_off_at"],
            )
            if sign_off
            else None,
            "payment": Payment.model_validate(dict(payment)) if payment else None,
        }
    )


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List the claims in queue order, with where each one stands."""
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT c.record, c.state, d.decision, d.payout FROM claims c"
            " LEFT JOIN decisions d USING (claim_id) ORDER BY c.position"
        ).fetchall()
    return [
        ClaimSummary.model_validate(
            json.loads(r["record"])
            | {"state": r["state"], "decision": r["decision"], "payout": r["payout"]}
        )
        for r in rows
    ]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get a claim in full, with its decision, sign-off and payment."""
    with db.transaction() as conn:
        return load_claim(conn, claim_id)


@app.get("/api/claims/{claim_id}/policy", operation_id="get_policy")
def get_policy(claim_id: str) -> Policy:
    """Get the policy for a claim, with its plan's limits and its add-ons."""
    with db.transaction() as conn:
        claim = claim_row(conn, claim_id)
        policy = json.loads(
            conn.execute(
                "SELECT record FROM policies WHERE policy_id = ?",
                (claim["policy_id"],),
            ).fetchone()["record"]
        )
        plans = reference(conn, "plans")
    return Policy.model_validate(
        policy
        | {
            "plan": next(
                Plan.model_validate(p)
                for p in plans["plans"]
                if p["plan"] == policy["plan"]
            ),
            "add_ons": [
                AddOn.model_validate(a)
                for a in plans["add_ons"]
                if a["add_on"] in policy["add_ons"]
            ],
            "deductible_applies_to": plans["deductible_applies_to"],
        }
    )


@app.get("/api/claims/{claim_id}/customer", operation_id="get_customer")
def get_customer(claim_id: str) -> Customer:
    """Get the customer for a claim, with their earlier claims."""
    with db.transaction() as conn:
        claim = claim_row(conn, claim_id)
        row = conn.execute(
            "SELECT record FROM customers WHERE customer_id = ?",
            (claim["customer_id"],),
        ).fetchone()
    return Customer.model_validate_json(row["record"])


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> Text:
    """Get the policy wording, the contract that decisions follow."""
    return Text(text=db.POLICY_WORDING.read_text(encoding="utf-8"))


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Text:
    """Get the UnderCover Agent's instructions."""
    return Text(text=db.INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT record FROM handlers ORDER BY handler_id"
        ).fetchall()
    return [Handler.model_validate_json(r["record"]) for r in rows]
