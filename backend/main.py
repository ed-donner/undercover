"""The UnderCover backend."""

import json
import sqlite3
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import main as agent
from backend.db import DATA, connect, read_data, start_up

COMPANY = read_data("company.json")
INSTRUCTIONS = Path(__file__).resolve().parent / "instructions.md"


def cents(amount: float) -> int:
    """Convert dollars to whole cents, so money is compared exactly."""
    return round(amount * 100)


def money(amount_cents: int) -> str:
    """Format cents as dollars, such as $1,250.00."""
    return f"${amount_cents / 100:,.2f}"


def now() -> str:
    """Return the time now in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


APPROVAL_LIMIT_CENTS = cents(COMPANY["payout_approval_limit"])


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


class Step(BaseModel):
    """One step the agent took on a claim."""

    thread_id: str
    kind: Literal["tool_call", "tool_result", "message", "error"]
    text: str


class Decision(BaseModel):
    """A decision on a claim, with the payout and the reasons for it."""

    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    calculation: str
    reason: str
    policy_section: str


class Payment(BaseModel):
    """A payment of an approved claim."""

    amount: float


class SignOff(BaseModel):
    """A handler's sign-off on a payout over the approval limit."""

    handler_id: str


def require_status(
    db: sqlite3.Connection, claim_id: str, status: str, refusal: str
) -> None:
    """Raise a 404 for an unknown claim, or a 409 if it is not in the given state."""
    row = db.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    if row["status"] != status:
        raise HTTPException(409, f"Claim {claim_id} {refusal}.")


def set_status(db: sqlite3.Connection, claim_id: str, status: str) -> None:
    """Move a claim to a new state."""
    db.execute("UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id))


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> dict[str, Any]:
    """Mark a waiting claim as in progress."""
    with connect() as db:
        require_status(db, claim_id, "waiting", "is not waiting, so it cannot start")
        set_status(db, claim_id, "in_progress")
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/run", operation_id="run_agent")
def run_agent(claim_id: str, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Start the UnderCover Agent on a waiting claim and return the run's thread id."""
    with connect() as db:
        require_status(
            db, claim_id, "waiting", "is not waiting, so the agent cannot start"
        )
    thread_id = uuid.uuid4().hex
    background_tasks.add_task(agent.run, claim_id, thread_id)
    return {"thread_id": thread_id}


@app.post("/api/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str) -> dict[str, Any]:
    """Return an in-progress claim with no decision to the queue."""
    with connect() as db:
        require_status(
            db, claim_id, "in_progress", "is not in progress, so it cannot be released"
        )
        set_status(db, claim_id, "waiting")
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: Step) -> dict[str, int]:
    """Record one step the agent took on a claim."""
    with connect() as db:
        claim_detail(db, claim_id)
        cursor = db.execute(
            "INSERT INTO steps (claim_id, thread_id, kind, text, recorded_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (claim_id, step.thread_id, step.kind, step.text, now()),
        )
    return {"step_id": cursor.lastrowid or 0}


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[dict[str, Any]]:
    """List the steps the agent took on a claim, oldest first."""
    with connect() as db:
        claim_detail(db, claim_id)
        rows = db.execute(
            "SELECT step_id, thread_id, kind, text, recorded_at FROM steps"
            " WHERE claim_id = ? ORDER BY step_id",
            (claim_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def check_payout(decision: Decision, payout_cents: int, claimed_cents: int) -> None:
    """Raise a 409 if the payout does not fit the decision."""
    if decision.decision != "approve":
        if payout_cents != 0:
            raise HTTPException(409, "A decline or a referral has a payout of $0.00.")
        return
    if payout_cents <= 0:
        raise HTTPException(409, "An approval needs a payout above $0.00.")
    if payout_cents > claimed_cents:
        raise HTTPException(
            409,
            f"The payout of {money(payout_cents)} is more than"
            f" the {money(claimed_cents)} claimed.",
        )


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: Decision) -> dict[str, Any]:
    """Record the decision on an in-progress claim."""
    with connect() as db:
        require_status(
            db, claim_id, "in_progress", "is not in progress, so it cannot be decided"
        )
        claim = find(db, "claims", "claim_id", claim_id)
        payout_cents = cents(decision.payout)
        check_payout(decision, payout_cents, cents(claim["amount_claimed"]))
        db.execute(
            "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.decision,
                payout_cents,
                decision.calculation,
                decision.reason,
                decision.policy_section,
                now(),
            ),
        )
        held = decision.decision == "approve" and payout_cents > APPROVAL_LIMIT_CENTS
        set_status(db, claim_id, "awaiting_signoff" if held else "decided")
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment) -> dict[str, Any]:
    """Pay an approved claim the approved payout."""
    with connect() as db:
        claim = claim_detail(db, claim_id)
        decision = claim["decision"]
        if decision is None or decision["decision"] != "approve":
            raise HTTPException(409, f"Claim {claim_id} has no approval to pay.")
        if claim["payment"] is not None:
            raise HTTPException(409, f"Claim {claim_id} is already paid.")
        payout_cents = cents(decision["payout"])
        if cents(payment.amount) != payout_cents:
            raise HTTPException(
                409,
                f"The amount {money(cents(payment.amount))} does not match"
                f" the approved payout of {money(payout_cents)}.",
            )
        if payout_cents > APPROVAL_LIMIT_CENTS and claim["sign_off"] is None:
            raise HTTPException(
                409,
                f"A payout over {money(APPROVAL_LIMIT_CENTS)} needs a handler's"
                " sign-off before it can be paid. The payment is held.",
            )
        db.execute(
            "INSERT INTO payments VALUES (?, ?, ?)", (claim_id, payout_cents, now())
        )
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, request: SignOff) -> dict[str, Any]:
    """Sign off a payout over the approval limit, which releases the payment."""
    with connect() as db:
        handler = find(db, "handlers", "handler_id", request.handler_id)
        require_status(db, claim_id, "awaiting_signoff", "is not waiting for sign-off")
        if not handler["can_approve_over_limit"]:
            raise HTTPException(
                403, f"{handler['name']} cannot approve payouts over the limit."
            )
        decided = now()
        payout_cents = cents(claim_detail(db, claim_id)["decision"]["payout"])
        db.execute(
            "INSERT INTO sign_offs VALUES (?, ?, ?)",
            (claim_id, request.handler_id, decided),
        )
        db.execute(
            "INSERT INTO payments VALUES (?, ?, ?)", (claim_id, payout_cents, decided)
        )
        set_status(db, claim_id, "decided")
        return claim_detail(db, claim_id)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the UnderCover Agent's instructions."""
    return {"text": INSTRUCTIONS.read_text(encoding="utf-8")}
