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
    DecisionIn,
    Handler,
    Payment,
    PaymentIn,
    Plan,
    Policy,
    SignOff,
    SignOffIn,
    State,
    Step,
    StepIn,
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


def conflict(message: str) -> HTTPException:
    """Return a 409 for a request the claim's state does not allow."""
    return HTTPException(status.HTTP_409_CONFLICT, message)


def set_state(conn: sqlite3.Connection, claim_id: str, state: State) -> None:
    """Move a claim to a new state."""
    conn.execute("UPDATE claims SET state = ? WHERE claim_id = ?", (state, claim_id))


def approval_limit(conn: sqlite3.Connection) -> float:
    """Return the payout above which a handler must sign off."""
    return reference(conn, "company")["payout_approval_limit"]


def pay(conn: sqlite3.Connection, claim_id: str, amount: float) -> None:
    """Record a payment; the primary key means a claim is never paid twice."""
    conn.execute("INSERT INTO payments VALUES (?, ?, ?)", (claim_id, amount, db.now()))
    set_state(conn, claim_id, "decided")


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> Claim:
    """Mark a waiting claim, or one whose last run stopped early, as in progress."""
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state not in ("waiting", "in_progress"):
            raise conflict(f"Claim {claim_id} is {state} and cannot be started")
        set_state(conn, claim_id, "in_progress")
        return load_claim(conn, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: StepIn) -> Step:
    """Record one step the agent took on a claim."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        row = conn.execute(
            "INSERT INTO steps (claim_id, thread_id, kind, text, created_at)"
            " VALUES (?, ?, ?, ?, ?) RETURNING *",
            (claim_id, step.thread_id, step.kind, step.text, db.now()),
        ).fetchone()
        return Step.model_validate(dict(row))


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[Step]:
    """List the steps the agent has taken on a claim, oldest first."""
    with db.transaction() as conn:
        claim_row(conn, claim_id)
        rows = conn.execute(
            "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
        ).fetchall()
    return [Step.model_validate(dict(r)) for r in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: DecisionIn) -> Claim:
    """Record the decision on a claim in progress: approve, decline or refer."""
    payout = round(decision.payout, 2)
    approve = decision.decision == "approve"
    if approve and payout == 0:
        raise HTTPException(422, "An approval needs a payout above 0")
    if not approve and payout != 0:
        raise HTTPException(422, "A decline or a referral has a payout of 0")
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state != "in_progress":
            raise conflict(
                f"Claim {claim_id} is {state}; a decision is recorded only while"
                " the claim is in progress"
            )
        conn.execute(
            "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.decision,
                payout,
                decision.reasons,
                decision.policy_section,
                db.now(),
            ),
        )
        if not approve:
            set_state(conn, claim_id, "decided")
        elif payout > approval_limit(conn):
            set_state(conn, claim_id, "waiting_for_sign_off")
        return load_claim(conn, claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: PaymentIn) -> Claim:
    """Pay an approved claim; a payout over the limit waits for a handler."""
    amount = round(payment.amount, 2)
    with db.transaction() as conn:
        claim = load_claim(conn, claim_id)
        decision = claim.decision
        if (
            claim.payment
            or decision is None
            or decision.decision != "approve"
            or decision.payout != amount
        ):
            raise conflict(f"Claim {claim_id} has no unpaid approval of ${amount:,.2f}")
        limit = approval_limit(conn)
        if amount > limit and claim.sign_off is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"A payout over ${limit:,.2f} needs a handler's sign-off. The claim"
                " is waiting for sign-off, and the payment will be made then.",
            )
        pay(conn, claim_id, amount)
        return load_claim(conn, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, body: SignOffIn) -> Claim:
    """Sign off a payout over the limit as a handler, which releases the payment."""
    with db.transaction() as conn:
        state = claim_row(conn, claim_id)["state"]
        if state != "waiting_for_sign_off":
            raise conflict(f"Claim {claim_id} is {state}, not waiting for sign-off")
        handler = handler_record(conn, body.handler_id)
        if not handler.can_approve_over_limit:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"{handler.name} cannot sign off payouts over the limit",
            )
        conn.execute(
            "INSERT INTO sign_offs VALUES (?, ?, ?)",
            (claim_id, handler.handler_id, db.now()),
        )
        payout = conn.execute(
            "SELECT payout FROM decisions WHERE claim_id = ?", (claim_id,)
        ).fetchone()["payout"]
        pay(conn, claim_id, payout)
        return load_claim(conn, claim_id)
