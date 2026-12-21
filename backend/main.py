"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from backend import db
from backend.models import (
    Claim,
    ClaimHistory,
    ClaimSummary,
    Decision,
    Handler,
    Payment,
    Policy,
    PolicyWording,
    SignOff,
)
from backend.seed import DATA, read, seed

COMPANY = read("company.json")

QUEUE = """
SELECT claim_id, customer_id, status, decision, payout,
    json_extract(customers.record, '$.name') AS customer_name,
    json_extract(claims.record, '$.claim_type') AS claim_type,
    json_extract(claims.record, '$.summary') AS summary,
    json_extract(claims.record, '$.amount_claimed') AS amount_claimed
FROM claims JOIN customers USING (customer_id)
ORDER BY position
"""
CLAIM = "SELECT * FROM claims WHERE claim_id = ?"
POLICY = "SELECT record FROM policies WHERE policy_id = ?"
CUSTOMER = "SELECT record FROM customers WHERE customer_id = ?"
HANDLER = "SELECT record FROM handlers WHERE handler_id = ?"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database the first time the backend starts."""
    if not db.path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def one(connection: sqlite3.Connection, query: str, key: str) -> sqlite3.Row:
    """Return the row the query finds for the key, or answer 404."""
    row = connection.execute(query, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{key} not found")
    return row


def record(connection: sqlite3.Connection, query: str, key: str) -> dict[str, object]:
    """Return the JSON record the query finds for the key, or answer 404."""
    return json.loads(one(connection, query, key)["record"])


def to_claim(connection: sqlite3.Connection, row: sqlite3.Row) -> Claim:
    """Build the full claim from its row."""
    decision = sign_off = payment = None
    if row["decision"]:
        decision = Decision.model_validate(dict(row))
    if row["signed_off_by"]:
        handler = record(connection, HANDLER, row["signed_off_by"])
        sign_off = SignOff(
            handler_id=row["signed_off_by"],
            handler_name=str(handler["name"]),
            signed_off_at=row["signed_off_at"],
        )
    if row["paid_at"]:
        payment = Payment(amount=row["paid_amount"], paid_at=row["paid_at"])
    return Claim.model_validate(
        json.loads(row["record"])
        | {
            "status": row["status"],
            "decision": decision,
            "sign_off": sign_off,
            "payment": payment,
        }
    )


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List the claims queue in order, with each claim's status and decision."""
    with db.connect() as connection:
        rows = connection.execute(QUEUE).fetchall()
    return [ClaimSummary.model_validate(dict(row)) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get one claim in full, with its decision, sign-off and payment."""
    with db.connect() as connection:
        return to_claim(connection, one(connection, CLAIM, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> Policy:
    """Get one policy, with its plan, add-ons, trip and travelers."""
    with db.connect() as connection:
        return Policy.model_validate(record(connection, POLICY, policy_id))


@app.get("/api/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> ClaimHistory:
    """Get a customer's name and earlier claims, without their contact details."""
    with db.connect() as connection:
        return ClaimHistory.model_validate(record(connection, CUSTOMER, customer_id))


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> PolicyWording:
    """Get the policy wording that decisions follow, with its version."""
    return PolicyWording(
        version=COMPANY["policy_wording_version"],
        text=(DATA / "policy_wording.md").read_text(encoding="utf-8"),
    )


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with db.connect() as connection:
        rows = connection.execute("SELECT record FROM handlers").fetchall()
    return [Handler.model_validate_json(row["record"]) for row in rows]
