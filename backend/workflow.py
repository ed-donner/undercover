"""Transactional claim transitions and the simulated payment guard."""

import sqlite3
from datetime import UTC, datetime

from backend.schemas import (
    Activity,
    ClaimState,
    ClaimStatus,
    Decision,
    DecisionInput,
    DecisionResult,
    EventType,
    Handler,
    Payment,
    SignOff,
    SignOffResult,
)
from backend.store import SIGN_OFF_QUERY, MissingRecord, Store


class WorkflowConflict(Exception):
    """Identify an action disallowed by the saved claim state."""


class InvalidDecision(Exception):
    """Identify a decision that references unavailable policy wording."""


def _claim_row(connection: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    row = connection.execute(
        "SELECT status, active_thread_id FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise MissingRecord("Claim not found")
    return row


def _require_owner(row: sqlite3.Row, thread_id: str) -> None:
    if row["status"] != "in_progress" or row["active_thread_id"] != thread_id:
        raise WorkflowConflict("This thread does not own an in-progress claim")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _add_event(
    connection: sqlite3.Connection,
    claim_id: str,
    thread_id: str | None,
    event_type: EventType,
) -> Activity:
    occurred_at = _now()
    event_id = connection.execute(
        """INSERT INTO claim_activity (claim_id, thread_id, event_type, occurred_at)
           VALUES (?, ?, ?, ?) RETURNING event_id""",
        (claim_id, thread_id, event_type, occurred_at),
    ).fetchone()[0]
    return Activity(
        event_id=event_id,
        thread_id=thread_id,
        event_type=event_type,
        occurred_at=occurred_at,
    )


def _set_status(
    connection: sqlite3.Connection, claim_id: str, status: ClaimStatus
) -> None:
    connection.execute(
        "UPDATE claims SET status = ?, active_thread_id = NULL WHERE claim_id = ?",
        (status, claim_id),
    )


def start(store: Store, claim_id: str, thread_id: str) -> ClaimState:
    """Assign a waiting claim to the requested thread."""
    with store.connect(write=True) as connection:
        updated = connection.execute(
            """UPDATE claims SET status = 'in_progress', active_thread_id = ?
               WHERE claim_id = ? AND status = 'waiting'""",
            (thread_id, claim_id),
        )
        if updated.rowcount:
            _add_event(connection, claim_id, thread_id, "started")
        else:
            _require_owner(_claim_row(connection, claim_id), thread_id)
        return ClaimState(claim_id=claim_id, status="in_progress")


def release(store: Store, claim_id: str, thread_id: str) -> ClaimState:
    """Return an unfinished claim to the waiting queue."""
    with store.connect(write=True) as connection:
        _require_owner(_claim_row(connection, claim_id), thread_id)
        _set_status(connection, claim_id, "waiting")
        _add_event(connection, claim_id, thread_id, "failed")
        return ClaimState(claim_id=claim_id, status="waiting")


def decide(store: Store, claim_id: str, data: DecisionInput) -> DecisionResult:
    """Save one decision and move the claim to its next status."""
    policy_title = store.policy_sections.get(data.policy_section)
    if policy_title is None:
        raise InvalidDecision("Policy section is absent from the wording")
    decision = Decision(
        outcome=data.outcome,
        payout_cents=data.payout_cents,
        reason=" ".join(data.reason_sentences),
        policy_section=data.policy_section,
        policy_title=policy_title,
        policy_wording_version=store.wording.version,
        decided_at=_now(),
    )
    status = (
        "waiting_for_sign_off"
        if data.payout_cents > store.approval_limit_cents
        else "decided"
    )
    with store.connect(write=True) as connection:
        _require_owner(_claim_row(connection, claim_id), data.thread_id)
        connection.execute(
            """INSERT INTO decisions VALUES
               (:claim_id, :outcome, :payout_cents, :reason, :policy_section,
                :policy_title, :policy_wording_version, :decided_at)""",
            {"claim_id": claim_id, **decision.model_dump()},
        )
        _set_status(connection, claim_id, status)
        _add_event(connection, claim_id, data.thread_id, "decided")
        return DecisionResult(claim_id=claim_id, status=status, decision=decision)


def handlers(store: Store) -> list[Handler]:
    """List the seeded handlers and their sign-off permissions."""
    with store.connect() as connection:
        return [
            Handler.model_validate(dict(row))
            for row in connection.execute("SELECT * FROM handlers ORDER BY handler_id")
        ]


def sign_off(store: Store, claim_id: str, handler_id: str) -> SignOffResult:
    """Record sign-off for an approved payout that exceeds the limit."""
    with store.connect(write=True) as connection:
        row = _claim_row(connection, claim_id)
        if row["status"] != "waiting_for_sign_off":
            raise WorkflowConflict("This claim is not waiting for sign-off")
        handler = connection.execute(
            "SELECT name, can_approve_over_limit FROM handlers WHERE handler_id = ?",
            (handler_id,),
        ).fetchone()
        if handler is None:
            raise MissingRecord("Handler not found")
        if not handler["can_approve_over_limit"]:
            raise WorkflowConflict("This handler cannot approve over-limit payouts")
        signed_at = _now()
        connection.execute(
            "INSERT INTO sign_offs VALUES (?, ?, ?)", (claim_id, handler_id, signed_at)
        )
        _set_status(connection, claim_id, "decided")
        _add_event(connection, claim_id, None, "signed_off")
        return SignOffResult(
            claim_id=claim_id,
            status="decided",
            sign_off=SignOff(
                handler_id=handler_id, handler_name=handler["name"], signed_at=signed_at
            ),
        )


def pay(store: Store, claim_id: str, amount_cents: int) -> Payment:
    """Check the saved approval and simulate payment once."""
    with store.connect(write=True) as connection:
        row = _claim_row(connection, claim_id)
        decision = connection.execute(
            "SELECT outcome, payout_cents FROM decisions WHERE claim_id = ?",
            (claim_id,),
        ).fetchone()
        if decision is None or decision["outcome"] != "approve":
            raise WorkflowConflict("Payment requires an approved decision")
        if row["status"] == "waiting_for_sign_off" or (
            decision["payout_cents"] > store.approval_limit_cents
            and connection.execute(SIGN_OFF_QUERY, (claim_id,)).fetchone() is None
        ):
            raise WorkflowConflict("Payment requires handler sign-off")
        if amount_cents != decision["payout_cents"]:
            raise WorkflowConflict("Payment amount must match the approved payout")
        existing = connection.execute(
            "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        if existing is not None:
            return Payment.model_validate(dict(existing))
        paid_at = _now()
        connection.execute(
            "INSERT INTO payments VALUES (?, ?, ?)", (claim_id, amount_cents, paid_at)
        )
        _add_event(connection, claim_id, None, "paid")
        return Payment(amount_cents=amount_cents, paid_at=paid_at)


def record_activity(
    store: Store, claim_id: str, thread_id: str, event_type: EventType
) -> Activity:
    """Record an observable agent action for its active claim."""
    with store.connect(write=True) as connection:
        _require_owner(_claim_row(connection, claim_id), thread_id)
        return _add_event(connection, claim_id, thread_id, event_type)
