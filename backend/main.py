"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

from backend import db
from backend.models import (
    AddOn,
    Claim,
    ClaimDetail,
    ClaimStatus,
    ClaimSummary,
    Customer,
    Decision,
    DecisionIn,
    Handler,
    HandlerName,
    Payment,
    PaymentIn,
    Plan,
    Policy,
    SignOffIn,
    Step,
    StepIn,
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


def now() -> str:
    """Return the time now, in UTC, as ISO 8601."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def find_payment(conn: sqlite3.Connection, claim_id: str) -> Payment | None:
    """Return a claim's payment, or None if it has not been paid."""
    row = conn.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        return None
    return Payment(
        amount=row["amount"],
        signed_off_by=handler_name(conn, row["signed_off_by"]),
        paid_at=row["paid_at"],
    )


def set_status(conn: sqlite3.Connection, claim_id: str, status: str) -> None:
    """Move a claim to a new status."""
    conn.execute("UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id))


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
        payment=find_payment(conn, claim_id),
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


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, conn: Connection) -> ClaimStatus:
    """Mark a waiting claim in progress, or restart one left in progress."""
    row = find_claim(conn, claim_id)
    if row["status"] not in ("waiting", "in_progress"):
        raise HTTPException(409, f"Claim {claim_id} is already {row['status']}")
    with conn:
        conn.execute("DELETE FROM steps WHERE claim_id = ?", (claim_id,))
        set_status(conn, claim_id, "in_progress")
    return ClaimStatus(claim_id=claim_id, status="in_progress")


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: StepIn, conn: Connection) -> Step:
    """Record one step of the agent's work on a claim."""
    row = find_claim(conn, claim_id)
    if row["status"] == "waiting":
        raise HTTPException(409, f"Claim {claim_id} has not been started")
    created_at = now()
    with conn:
        cursor = conn.execute(
            "INSERT INTO steps (claim_id, thread_id, kind, name, content, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (claim_id, step.thread_id, step.kind, step.name, step.content, created_at),
        )
    return Step(
        step_id=cursor.lastrowid or 0, created_at=created_at, **step.model_dump()
    )


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(
    claim_id: str, decision: DecisionIn, conn: Connection
) -> ClaimStatus:
    """Record a decision on a claim in progress: approve, decline or refer."""
    row = find_claim(conn, claim_id)
    if row["status"] != "in_progress":
        raise HTTPException(
            409, f"Claim {claim_id} is {row['status']}, not in_progress"
        )
    limit = db.setting(conn, "company")["payout_approval_limit"]
    over_limit = decision.decision == "approve" and decision.payout > limit
    status = "awaiting_sign_off" if over_limit else "decided"
    with conn:
        conn.execute(
            "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.decision,
                round(decision.payout, 2),
                decision.reason,
                decision.policy_section,
                now(),
            ),
        )
        set_status(conn, claim_id, status)
    return ClaimStatus(claim_id=claim_id, status=status)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: PaymentIn, conn: Connection) -> Payment:
    """Pay an approved claim its payout, unless it needs a handler's sign-off."""
    find_claim(conn, claim_id)
    decision = conn.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if decision is None or decision["decision"] != "approve":
        raise HTTPException(409, f"Claim {claim_id} has not been approved")
    if find_payment(conn, claim_id):
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    if round(payment.amount, 2) != decision["payout"]:
        raise HTTPException(
            409,
            f"The approved payout is {money(decision['payout'])}, "
            f"not {money(payment.amount)}",
        )
    limit = db.setting(conn, "company")["payout_approval_limit"]
    if decision["payout"] > limit:
        raise HTTPException(
            409,
            f"A payout over {money(limit)} needs a handler's sign-off. "
            "The payment waits until a handler signs off.",
        )
    paid = Payment(amount=decision["payout"], signed_off_by=None, paid_at=now())
    with conn:
        conn.execute(
            "INSERT INTO payments VALUES (?, ?, NULL, ?)",
            (claim_id, paid.amount, paid.paid_at),
        )
    return paid


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOffIn, conn: Connection) -> Payment:
    """A handler signs off a payout over the limit, which releases the payment."""
    row = find_claim(conn, claim_id)
    handler = db.record(conn, "handlers", "handler_id", sign_off.handler_id)
    if handler is None:
        raise HTTPException(404, f"There is no handler {sign_off.handler_id}")
    if not handler["can_approve_over_limit"]:
        raise HTTPException(403, f"{handler['name']} cannot sign off this payout")
    if row["status"] != "awaiting_sign_off":
        raise HTTPException(409, f"Claim {claim_id} is not waiting for sign-off")
    payout = conn.execute(
        "SELECT payout FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()["payout"]
    paid = Payment(
        amount=payout,
        signed_off_by=HandlerName(handler_id=sign_off.handler_id, name=handler["name"]),
        paid_at=now(),
    )
    with conn:
        conn.execute(
            "INSERT INTO payments VALUES (?, ?, ?, ?)",
            (claim_id, paid.amount, sign_off.handler_id, paid.paid_at),
        )
        set_status(conn, claim_id, "decided")
    return paid
