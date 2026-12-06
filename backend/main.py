"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException

from backend import db
from backend.models import (
    Claim,
    ClaimHistory,
    ClaimSummary,
    Handler,
    Policy,
    PolicyWording,
)
from backend.seed import DATA, seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if there isn't one yet."""
    if not db.path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)

Db = Annotated[sqlite3.Connection, Depends(db.database, scope="function")]


def find_claim(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or raise 404 if there's no such claim."""
    row = connection.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


RECORD_QUERIES = {
    "policy": "SELECT record FROM policies WHERE policy_id = ?",
    "customer": "SELECT record FROM customers WHERE customer_id = ?",
    "handler": "SELECT record FROM handlers WHERE handler_id = ?",
}


def find_record(
    connection: sqlite3.Connection,
    kind: Literal["policy", "customer", "handler"],
    record_id: str,
) -> dict[str, Any]:
    """Return a policy, customer or handler record, or raise 404."""
    row = connection.execute(RECORD_QUERIES[kind], (record_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No {kind} {record_id}")
    return json.loads(row["record"])


def to_claim(row: sqlite3.Row) -> Claim:
    """Turn a claims row into a Claim."""
    return Claim.model_validate(
        dict(row)
        | {"items": json.loads(row["items"]), "documents": json.loads(row["documents"])}
    )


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
    return to_claim(find_claim(connection, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, connection: Db) -> Policy:
    """Get a policy: its plan, add-ons, trip and travelers."""
    return Policy.model_validate(find_record(connection, "policy", policy_id))


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str, connection: Db) -> ClaimHistory:
    """Get a customer's name and earlier claims, without their contact details."""
    return ClaimHistory.model_validate(find_record(connection, "customer", customer_id))


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> PolicyWording:
    """Get the policy wording, the contract that decisions follow."""
    return PolicyWording(
        wording=(DATA / "policy_wording.md").read_text(encoding="utf-8")
    )


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[Handler]:
    """List the claims handlers who can sign off payouts."""
    rows = connection.execute(
        "SELECT record FROM handlers ORDER BY handler_id"
    ).fetchall()
    return [Handler.model_validate_json(row["record"]) for row in rows]
