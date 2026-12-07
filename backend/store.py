"""Reading and changing claims, including the rule that guards every payment."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import HTTPException

from backend.models import Claim, DecisionRequest, Step, StepRequest
from backend.seed import load

APPROVAL_LIMIT: float = load("company.json")["payout_approval_limit"]

RECORD_QUERIES = {
    "policy": "SELECT record FROM policies WHERE policy_id = ?",
    "customer": "SELECT record FROM customers WHERE customer_id = ?",
    "handler": "SELECT record FROM handlers WHERE handler_id = ?",
}


def now() -> str:
    """The current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def dollars(amount: float) -> str:
    """Format an amount as US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def find_claim(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    """Return a claim's row, or raise 404 if there's no such claim."""
    row = connection.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    return row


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


def read_claim(connection: sqlite3.Connection, claim_id: str) -> Claim:
    """Return a claim in full, or raise 404."""
    row = find_claim(connection, claim_id)
    return Claim.model_validate(
        dict(row)
        | {"items": json.loads(row["items"]), "documents": json.loads(row["documents"])}
    )


def start(connection: sqlite3.Connection, claim_id: str) -> None:
    """Mark a claim as in progress; one already in progress can be started again."""
    status = find_claim(connection, claim_id)["status"]
    if status not in {"waiting", "in_progress"}:
        raise HTTPException(409, f"Claim {claim_id} is {status} and can't be started")
    connection.execute(
        "UPDATE claims SET status = 'in_progress' WHERE claim_id = ?", (claim_id,)
    )


def decide(
    connection: sqlite3.Connection, claim_id: str, request: DecisionRequest
) -> None:
    """Record a decision; an approval over the limit waits for a handler's sign-off."""
    status = find_claim(connection, claim_id)["status"]
    if status != "in_progress":
        raise HTTPException(
            409,
            f"Claim {claim_id} is {status}; only a claim in progress can be decided",
        )
    payout = round(request.payout, 2)
    over_limit = request.decision == "approve" and payout > APPROVAL_LIMIT
    connection.execute(
        """UPDATE claims SET status = ?, decision = ?, payout = ?, reason = ?,
        policy_section = ?, decided_at = ? WHERE claim_id = ?""",
        (
            "waiting_for_sign_off" if over_limit else "decided",
            request.decision,
            payout,
            request.reason,
            request.policy_section,
            now(),
            claim_id,
        ),
    )


def pay(connection: sqlite3.Connection, claim_id: str, amount: float) -> None:
    """Pay an approved claim; the only way any payment is made."""
    claim = find_claim(connection, claim_id)
    if claim["decision"] != "approve":
        raise HTTPException(
            409, f"Claim {claim_id} isn't approved, so it can't be paid"
        )
    if claim["paid_amount"] is not None:
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    if round(amount, 2) != claim["payout"]:
        raise HTTPException(
            409, f"The amount must be the approved payout of {dollars(claim['payout'])}"
        )
    if claim["payout"] > APPROVAL_LIMIT and claim["signed_off_by"] is None:
        raise HTTPException(
            403,
            f"A payout over {dollars(APPROVAL_LIMIT)} needs a handler's sign-off "
            "before it can be paid",
        )
    connection.execute(
        "UPDATE claims SET paid_amount = ?, paid_at = ? WHERE claim_id = ?",
        (claim["payout"], now(), claim_id),
    )


def sign_off(connection: sqlite3.Connection, claim_id: str, handler_id: str) -> None:
    """Record a handler's sign-off on a payout over the limit, then pay it."""
    claim = find_claim(connection, claim_id)
    handler = find_record(connection, "handler", handler_id)
    if claim["status"] != "waiting_for_sign_off":
        raise HTTPException(409, f"Claim {claim_id} isn't waiting for sign-off")
    if not handler["can_approve_over_limit"]:
        raise HTTPException(
            403, f"{handler['name']} can't sign off payouts over the limit"
        )
    connection.execute(
        """UPDATE claims SET status = 'decided', signed_off_by = ?, signed_off_at = ?
        WHERE claim_id = ?""",
        (handler_id, now(), claim_id),
    )
    pay(connection, claim_id, claim["payout"])


def add_step(
    connection: sqlite3.Connection, claim_id: str, request: StepRequest
) -> Step:
    """Record one step of the agent's work on a claim."""
    find_claim(connection, claim_id)
    (row,) = connection.execute(
        """INSERT INTO steps (claim_id, thread_id, kind, title, detail, created_at)
        VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
        (
            claim_id,
            request.thread_id,
            request.kind,
            request.title,
            request.detail,
            now(),
        ),
    ).fetchall()
    return Step.model_validate(dict(row))


def list_steps(connection: sqlite3.Connection, claim_id: str) -> list[Step]:
    """Return the agent's steps on a claim, in the order they happened."""
    find_claim(connection, claim_id)
    rows = connection.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    ).fetchall()
    return [Step.model_validate(dict(row)) for row in rows]
