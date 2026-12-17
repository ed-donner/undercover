"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend.db import ensure_db, get_db

INSTRUCTIONS = Path(__file__).parent / "instructions.md"

Db = Annotated[sqlite3.Connection, Depends(get_db)]

WAITING = "waiting"
IN_PROGRESS = "in_progress"
AWAITING_SIGN_OFF = "awaiting_sign_off"
DECIDED = "decided"
STATUS_LABELS = {
    WAITING: "waiting",
    IN_PROGRESS: "in progress",
    AWAITING_SIGN_OFF: "waiting for sign-off",
    DECIDED: "decided",
}


class StartRequest(BaseModel):
    thread_id: str


class StepRequest(BaseModel):
    thread_id: str
    kind: Literal["tool_call", "tool_result", "reply"]
    name: str
    content: str


class DecisionRequest(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0, description="In US dollars; 0 unless approved")
    reason: str = Field(min_length=1, description="Two or three sentences")
    policy_section: str = Field(min_length=1, description="Such as '3. Trip Delay'")

    @model_validator(mode="after")
    def only_approvals_pay(self) -> Self:
        """A decline or a referral pays nothing."""
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("A decline or a referral has a payout of 0")
        return self


class PaymentRequest(BaseModel):
    amount: float = Field(gt=0, description="In US dollars")


class SignOffRequest(BaseModel):
    handler_id: str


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


def now() -> str:
    """Return the time now, in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def claim_status(db: sqlite3.Connection, claim_id: str) -> str:
    """Return a claim's status, or raise 404."""
    return find(db, "SELECT status FROM claims WHERE claim_id = ?", claim_id)["status"]


def set_status(db: sqlite3.Connection, claim_id: str, status: str) -> None:
    """Move a claim to a new status."""
    db.execute("UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id))


def approval_limit(db: sqlite3.Connection) -> float:
    """Return the payout over which a handler must sign off."""
    row = find(db, "SELECT value FROM settings WHERE key = ?", "payout_approval_limit")
    return json.loads(row["value"])


def record_step(
    db: sqlite3.Connection, claim_id: str, values: dict[str, str]
) -> dict[str, Any]:
    """Log one step of an agent's work on a claim."""
    created_at = now()
    cursor = db.execute(
        """
        INSERT INTO steps (claim_id, thread_id, kind, name, content, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            claim_id,
            values["thread_id"],
            values["kind"],
            values["name"],
            values["content"],
            created_at,
        ),
    )
    return {
        "step_id": cursor.lastrowid,
        "claim_id": claim_id,
        **values,
        "created_at": created_at,
    }


def record_payment(db: sqlite3.Connection, claim_id: str, amount: float) -> None:
    """Record a payment and close the claim."""
    db.execute("INSERT INTO payments VALUES (?, ?, ?)", (claim_id, amount, now()))
    set_status(db, claim_id, DECIDED)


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


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, body: StartRequest, db: Db) -> dict[str, Any]:
    """Mark a waiting claim as in progress, at the start of an agent's run."""
    status = claim_status(db, claim_id)
    if status not in (WAITING, IN_PROGRESS):
        raise HTTPException(
            409, f"{claim_id} is {STATUS_LABELS[status]}, so it can't be started"
        )
    with db:
        db.execute("DELETE FROM decisions WHERE claim_id = ?", (claim_id,))
        set_status(db, claim_id, IN_PROGRESS)
        record_step(
            db,
            claim_id,
            {
                "thread_id": body.thread_id,
                "kind": "start",
                "name": "start_claim",
                "content": f"Started work on {claim_id}",
            },
        )
    return claim_view(db, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, body: StepRequest, db: Db) -> dict[str, Any]:
    """Log one step of the agent's work on a claim."""
    claim_status(db, claim_id)
    with db:
        return record_step(db, claim_id, body.model_dump())


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, db: Db) -> list[dict[str, Any]]:
    """List the steps of the agent's work on a claim, in order."""
    claim_status(db, claim_id)
    rows = db.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, body: DecisionRequest, db: Db) -> dict[str, Any]:
    """Approve, decline or refer a claim in progress, with the reason."""
    status = claim_status(db, claim_id)
    if status != IN_PROGRESS:
        raise HTTPException(
            409, f"{claim_id} is {STATUS_LABELS[status]}, so it can't be decided"
        )
    payout = round(body.payout, 2)
    if body.decision != "approve":
        status = DECIDED
    elif payout > approval_limit(db):
        status = AWAITING_SIGN_OFF
    with db:
        db.execute(
            """
            INSERT INTO decisions
                (claim_id, decision, payout, reason, policy_section, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                body.decision,
                payout,
                body.reason,
                body.policy_section,
                now(),
            ),
        )
        set_status(db, claim_id, status)
    return claim_view(db, claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, body: PaymentRequest, db: Db) -> dict[str, Any]:
    """Pay an approved claim its payout; over the limit, only after sign-off."""
    claim = claim_view(db, claim_id)
    decision = claim["decision"]
    amount = round(body.amount, 2)
    if decision is None or decision["decision"] != "approve":
        raise HTTPException(409, f"{claim_id} has no approval to pay")
    if claim["payment"] is not None:
        raise HTTPException(409, f"{claim_id} is already paid")
    if amount != decision["payout"]:
        raise HTTPException(
            409,
            f"{money(amount)} doesn't match the approved payout of "
            f"{money(decision['payout'])}",
        )
    limit = approval_limit(db)
    if amount > limit and claim["sign_off"] is None:
        raise HTTPException(
            403,
            f"A payout over {money(limit)} needs a handler's sign-off. "
            "The payment waits until a handler signs off.",
        )
    with db:
        record_payment(db, claim_id, amount)
    return claim_view(db, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, body: SignOffRequest, db: Db) -> dict[str, Any]:
    """Sign off an approval over the limit as a handler, and pay it."""
    handler = json.loads(
        find(db, "SELECT data FROM handlers WHERE handler_id = ?", body.handler_id)[
            "data"
        ]
    )
    claim = claim_view(db, claim_id)
    if claim["status"] != AWAITING_SIGN_OFF:
        raise HTTPException(
            409,
            f"{claim_id} is {STATUS_LABELS[claim['status']]}, "
            "so it has no payout waiting for sign-off",
        )
    if not handler["can_approve_over_limit"]:
        raise HTTPException(403, f"{handler['name']} can't sign off this payout")
    with db:
        db.execute(
            """
            UPDATE decisions SET signed_off_by = ?, signed_off_at = ?
            WHERE claim_id = ?
            """,
            (body.handler_id, now(), claim_id),
        )
        record_payment(db, claim_id, claim["decision"]["payout"])
    return claim_view(db, claim_id)
