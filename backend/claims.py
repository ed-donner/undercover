"""The claims queue: reading claims and moving them through their states."""

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

from backend.models import (
    Claim,
    ClaimSummary,
    Failure,
    NewDecision,
    NewStep,
    Payment,
    SignOff,
    Status,
    Step,
)
from backend.records import NotFoundError, approval_limit, get_record


def claim_fields(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """Merge a claim row's stored record with its state and decision."""
    data = json.loads(row["data"])
    customer = get_record(connection, "customer", data["customer_id"])
    state = dict(row)
    del state["data"], state["position"]
    return {**data, **state, "customer_name": customer["name"]}


def list_claims(connection: sqlite3.Connection) -> list[ClaimSummary]:
    """Return the queue in order."""
    rows = connection.execute("SELECT * FROM claims ORDER BY position").fetchall()
    return [ClaimSummary(**claim_fields(connection, row)) for row in rows]


def get_claim(connection: sqlite3.Connection, claim_id: str) -> Claim:
    """Return one claim in full, or raise NotFoundError."""
    row = connection.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"No claim {claim_id}")
    return Claim(**claim_fields(connection, row))


class ClaimRuleError(Exception):
    """The request breaks a rule of the claims process."""


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def require_status(claim: Claim, status: Status) -> None:
    """Raise ClaimRuleError unless the claim is in the given state."""
    if claim.status != status:
        raise ClaimRuleError(f"{claim.claim_id} is {claim.status}, not {status}")


def start_claim(connection: sqlite3.Connection, claim_id: str) -> Claim:
    """Move a waiting claim to in_progress, keeping the steps of earlier tries."""
    require_status(get_claim(connection, claim_id), "waiting")
    connection.execute(
        "UPDATE claims SET status = 'in_progress' WHERE claim_id = ?", (claim_id,)
    )
    return get_claim(connection, claim_id)


def add_step(connection: sqlite3.Connection, claim_id: str, step: NewStep) -> Step:
    """Record one step the agent took on a claim."""
    get_claim(connection, claim_id)
    created_at = now()
    connection.execute(
        "INSERT INTO steps (claim_id, kind, text, created_at) VALUES (?, ?, ?, ?)",
        (claim_id, step.kind, step.text, created_at),
    )
    return Step(kind=step.kind, text=step.text, created_at=created_at)


def list_steps(connection: sqlite3.Connection, claim_id: str) -> list[Step]:
    """Return the agent's steps on a claim, in order."""
    get_claim(connection, claim_id)
    rows = connection.execute(
        "SELECT kind, text, created_at FROM steps WHERE claim_id = ? ORDER BY step_id",
        (claim_id,),
    ).fetchall()
    return [Step(**dict(row)) for row in rows]


def record_decision(
    connection: sqlite3.Connection, claim_id: str, decision: NewDecision
) -> Claim:
    """Record the decision; a payout over the limit waits for sign-off."""
    require_status(get_claim(connection, claim_id), "in_progress")
    over_limit = decision.payout > approval_limit(connection)
    status = "awaiting_signoff" if over_limit else "decided"
    connection.execute(
        "UPDATE claims SET status = ?, decision = ?, payout = ?, reason = ?,"
        " policy_section = ?, decided_at = ? WHERE claim_id = ?",
        (
            status,
            decision.decision,
            decision.payout,
            decision.reason,
            decision.policy_section,
            now(),
            claim_id,
        ),
    )
    return get_claim(connection, claim_id)


def save_payment(connection: sqlite3.Connection, claim_id: str, amount: float) -> None:
    """Record a payment on a claim."""
    connection.execute(
        "UPDATE claims SET paid_amount = ?, paid_at = ? WHERE claim_id = ?",
        (amount, now(), claim_id),
    )


def pay_claim(connection: sqlite3.Connection, claim_id: str, payment: Payment) -> Claim:
    """Pay an approved claim, refusing anything the rules do not allow."""
    claim = get_claim(connection, claim_id)
    if claim.status == "awaiting_signoff":
        raise ClaimRuleError(f"{claim_id} needs a handler's sign-off before payment")
    require_status(claim, "decided")
    if claim.decision != "approve":
        raise ClaimRuleError(f"{claim_id} was not approved")
    if claim.paid_amount is not None:
        raise ClaimRuleError(f"{claim_id} has already been paid")
    if payment.amount != claim.payout:
        raise ClaimRuleError(
            f"The amount {payment.amount:.2f} is not the approved payout"
            f" {claim.payout:.2f}"
        )
    save_payment(connection, claim_id, payment.amount)
    return get_claim(connection, claim_id)


def sign_off_claim(
    connection: sqlite3.Connection, claim_id: str, sign_off: SignOff
) -> Claim:
    """A handler signs off an approval over the limit, releasing its payment."""
    claim = get_claim(connection, claim_id)
    handler = get_record(connection, "handler", sign_off.handler_id)
    require_status(claim, "awaiting_signoff")
    if not handler["can_approve_over_limit"]:
        raise ClaimRuleError(f"{handler['name']} cannot sign off this payout")
    connection.execute(
        "UPDATE claims SET status = 'decided', signed_off_by = ?, signed_off_at = ?"
        " WHERE claim_id = ?",
        (sign_off.handler_id, now(), claim_id),
    )
    save_payment(connection, claim_id, claim.payout or 0)
    return get_claim(connection, claim_id)


MAX_ATTEMPTS = 2


def record_failure(
    connection: sqlite3.Connection, claim_id: str, failure: Failure
) -> Claim:
    """Put a failed claim back in the queue, or after two tries refer it."""
    claim = get_claim(connection, claim_id)
    require_status(claim, "in_progress")
    add_step(connection, claim_id, NewStep(kind="error", text=failure.error))
    attempts = claim.attempts + 1
    connection.execute(
        "UPDATE claims SET status = 'waiting', attempts = ? WHERE claim_id = ?",
        (attempts, claim_id),
    )
    if attempts >= MAX_ATTEMPTS:
        reason = (
            f"The agent could not finish this claim after {attempts} tries:"
            f" {failure.error}. A handler should decide it."
        )
        connection.execute(
            "UPDATE claims SET status = 'decided', decision = 'refer', payout = 0,"
            " reason = ?, policy_section = 'None', decided_at = ? WHERE claim_id = ?",
            (reason, now(), claim_id),
        )
    return get_claim(connection, claim_id)
