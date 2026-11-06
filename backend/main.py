"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException

from backend.db import DATA, connect, read_data, start_up

COMPANY = read_data("company.json")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Prepare the database when the backend starts."""
    with connect() as db:
        start_up(db)
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def dollars(cents: int) -> float:
    """Convert whole cents to dollars."""
    return cents / 100


def find(db: sqlite3.Connection, table: str, key: str, value: str) -> dict[str, Any]:
    """Return one record's data by id, or raise a 404."""
    row = db.execute(
        f"SELECT data FROM {table} WHERE {key} = ?",  # noqa: S608 - names are constants
        (value,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No record {value}")
    return json.loads(row["data"])


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims queue with where each claim stands."""
    with connect() as db:
        rows = db.execute(
            """SELECT c.claim_id, c.status, c.data, cu.data AS customer,
                      d.decision, d.payout_cents, p.claim_id AS paid
               FROM claims c
               JOIN customers cu
                 ON cu.customer_id = json_extract(c.data, '$.customer_id')
               LEFT JOIN decisions d ON d.claim_id = c.claim_id
               LEFT JOIN payments p ON p.claim_id = c.claim_id
               ORDER BY c.claim_id"""
        ).fetchall()
    claims = []
    for row in rows:
        claim = json.loads(row["data"])
        claims.append(
            {
                "claim_id": row["claim_id"],
                "customer_name": json.loads(row["customer"])["name"],
                "claim_type": claim["claim_type"],
                "summary": claim["summary"],
                "amount_claimed": claim["amount_claimed"],
                "submitted_on": claim["submitted_on"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": None
                if row["payout_cents"] is None
                else dollars(row["payout_cents"]),
                "paid": row["paid"] is not None,
            }
        )
    return claims


def claim_detail(db: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim with its state, decision, payment and sign-off."""
    row = db.execute(
        "SELECT status, data FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    decision = db.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    payment = db.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    sign_off = db.execute(
        "SELECT * FROM sign_offs WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    return json.loads(row["data"]) | {
        "status": row["status"],
        "decision": None
        if decision is None
        else {
            "decision": decision["decision"],
            "payout": dollars(decision["payout_cents"]),
            "calculation": decision["calculation"],
            "reason": decision["reason"],
            "policy_section": decision["policy_section"],
            "decided_at": decision["decided_at"],
        },
        "payment": None
        if payment is None
        else {
            "amount": dollars(payment["amount_cents"]),
            "paid_at": payment["paid_at"],
        },
        "sign_off": None
        if sign_off is None
        else {"handler_id": sign_off["handler_id"], "signed_at": sign_off["signed_at"]},
    }


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full, with its decision, payment and sign-off."""
    with connect() as db:
        return claim_detail(db, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy with its plan's limits and deductible and its add-ons."""
    with connect() as db:
        policy = find(db, "policies", "policy_id", policy_id)
        plan = find(db, "plans", "plan", policy["plan"])
        add_ons = [find(db, "add_ons", "add_on", a) for a in policy["add_ons"]]
    return policy | {"plan_details": plan, "add_on_details": add_ons}


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str) -> dict[str, Any]:
    """Get a customer's contact details and claim history."""
    with connect() as db:
        return find(db, "customers", "customer_id", customer_id)


@app.get("/api/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> dict[str, Any]:
    """Get a customer's earlier claims, without their contact details."""
    with connect() as db:
        customer = find(db, "customers", "customer_id", customer_id)
    return {
        "customer_id": customer_id,
        "customer_since": customer["customer_since"],
        "previous_claims": customer["previous_claims"],
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Get the policy wording, the contract with the customer."""
    return {
        "version": COMPANY["policy_wording_version"],
        "text": (DATA / "policy_wording.md").read_text(encoding="utf-8"),
    }


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    with connect() as db:
        rows = db.execute("SELECT data FROM handlers ORDER BY handler_id").fetchall()
    return [json.loads(row["data"]) for row in rows]
