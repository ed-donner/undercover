"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

from backend import db
from backend.models import (
    AddOn,
    Claim,
    ClaimDetail,
    ClaimSummary,
    Customer,
    Decision,
    Handler,
    HandlerName,
    Payment,
    Plan,
    Policy,
    Step,
    Text,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if it does not exist yet."""
    if not db.db_path().exists():
        db.seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)

Connection = Annotated[sqlite3.Connection, Depends(db.connection)]


def find_claim(conn: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or raise a 404."""
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"There is no claim {claim_id}")
    return row


def handler_name(
    conn: sqlite3.Connection, handler_id: str | None
) -> HandlerName | None:
    """Return a handler's id and name, or None when there is no handler."""
    if handler_id is None:
        return None
    handler = db.record(conn, "handlers", "handler_id", handler_id)
    return HandlerName(handler_id=handler_id, name=handler["name"])


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(conn: Connection) -> list[ClaimSummary]:
    """List the claims queue in order."""
    rows = conn.execute("SELECT * FROM claims ORDER BY position").fetchall()
    summaries = []
    for row in rows:
        claim = json.loads(row["data"])
        customer = db.record(conn, "customers", "customer_id", claim["customer_id"])
        summaries.append(
            ClaimSummary(
                **claim | {"status": row["status"]}, customer_name=customer["name"]
            )
        )
    return summaries


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, conn: Connection) -> ClaimDetail:
    """Get a claim in full, with its policy, history, decision and steps."""
    row = find_claim(conn, claim_id)
    claim = Claim(**json.loads(row["data"]) | {"status": row["status"]})
    policy = Policy(**db.record(conn, "policies", "policy_id", claim.policy_id))
    plans = db.setting(conn, "plans")
    plan = next(p for p in plans["plans"] if p["plan"] == policy.plan)
    decision = conn.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    payment = conn.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    steps = conn.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    ).fetchall()
    return ClaimDetail(
        claim=claim,
        policy=policy,
        plan=Plan(**plan, deductible_applies_to=plans["deductible_applies_to"]),
        add_ons=[AddOn(**a) for a in plans["add_ons"] if a["add_on"] in policy.add_ons],
        customer=Customer(
            **db.record(conn, "customers", "customer_id", claim.customer_id)
        ),
        decision=Decision(**dict(decision)) if decision else None,
        payment=Payment(
            amount=payment["amount"],
            signed_off_by=handler_name(conn, payment["signed_off_by"]),
            paid_at=payment["paid_at"],
        )
        if payment
        else None,
        steps=[Step(**dict(step)) for step in steps],
    )


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> Text:
    """Get the policy wording as Markdown."""
    return Text(text=db.POLICY_WORDING.read_text(encoding="utf-8"))


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Text:
    """Get the UnderCover Agent's instructions as Markdown."""
    return Text(text=db.INSTRUCTIONS.read_text(encoding="utf-8"))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(conn: Connection) -> list[Handler]:
    """List the claims handlers."""
    rows = conn.execute("SELECT data FROM handlers ORDER BY handler_id").fetchall()
    return [Handler(**json.loads(row["data"])) for row in rows]
