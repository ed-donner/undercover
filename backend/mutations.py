"""Write operations and lifecycle enforcement for UnderCover claims."""

import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException, status

from backend.queries import fetch_claim, fetch_run
from backend.schemas import (
    AgentRunResponse,
    ClaimDetail,
    ClaimStep,
    DecisionCreate,
    FailClaimRequest,
    PayRequest,
    RunCreateRequest,
    RunFinishRequest,
    RunTodosReplaceRequest,
    SignOffRequest,
    StepCreate,
)

CENTS_PRECISION = 2
MAX_ATTEMPTS = 2
FINALIZED_STATUSES = ("decided", "waiting_for_sign_off", "left_for_handler")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _require_claim_row(conn: sqlite3.Connection, claim_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim {claim_id} not found",
        )
    return row


def _ensure_not_finalized(row: sqlite3.Row) -> None:
    if row["status"] in FINALIZED_STATUSES or row["paid"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Claim {row['claim_id']} is already {row['status']}",
        )


def _approval_limit(conn: sqlite3.Connection) -> float:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'payout_approval_limit'"
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Missing payout_approval_limit setting",
        )
    return float(row["value"])


def begin_claim(conn: sqlite3.Connection, claim_id: str) -> ClaimDetail:
    """Reset prior step artifacts and mark a waiting claim as in_progress."""
    row = _require_claim_row(conn, claim_id)
    _ensure_not_finalized(row)
    conn.execute("DELETE FROM agent_steps WHERE claim_id = ?", (claim_id,))
    conn.execute(
        """
        UPDATE claims
        SET status = 'in_progress',
            decision = NULL,
            payout = NULL,
            rationale = NULL,
            policy_section = NULL,
            sign_off_required = 0,
            signed_off = 0,
            signed_off_by = NULL,
            signed_off_at = NULL,
            paid = 0,
            paid_amount = NULL,
            paid_at = NULL,
            decided_at = NULL
        WHERE claim_id = ?
        """,
        (claim_id,),
    )
    return fetch_claim(conn, claim_id)


def append_step(
    conn: sqlite3.Connection, claim_id: str, payload: StepCreate
) -> ClaimStep:
    """Append one agent activity step to a claim."""
    _require_claim_row(conn, claim_id)
    created_at = _utc_now()
    cursor = conn.execute(
        """
        INSERT INTO agent_steps (claim_id, step_type, summary, detail, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (claim_id, payload.step_type, payload.summary, payload.detail, created_at),
    )
    step_id = int(cursor.lastrowid or 0)
    return ClaimStep(
        id=step_id,
        claim_id=claim_id,
        step_type=payload.step_type,
        summary=payload.summary,
        detail=payload.detail,
        created_at=created_at,
    )


def record_claim_failure(
    conn: sqlite3.Connection, claim_id: str, payload: FailClaimRequest
) -> ClaimDetail:
    """Record a failed attempt: requeue on first failure or leave for handler."""
    row = _require_claim_row(conn, claim_id)
    _ensure_not_finalized(row)
    attempts = int(row["attempts"]) + 1
    next_status = "waiting" if attempts < MAX_ATTEMPTS else "left_for_handler"
    conn.execute(
        """
        UPDATE claims
        SET status = ?, attempts = ?, failure_reason = ?
        WHERE claim_id = ?
        """,
        (next_status, attempts, payload.reason, claim_id),
    )
    append_step(
        conn,
        claim_id,
        StepCreate(
            step_type="error",
            summary=f"Attempt {attempts} failed ({next_status})",
            detail=payload.reason,
        ),
    )
    return fetch_claim(conn, claim_id)


def save_decision(
    conn: sqlite3.Connection, claim_id: str, payload: DecisionCreate
) -> ClaimDetail:
    """Record a claim decision and set status based on the approval limit."""
    row = _require_claim_row(conn, claim_id)
    _ensure_not_finalized(row)
    if payload.payout < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Payout cannot be negative",
        )
    if payload.decision != "approve" and payload.payout != 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Declined or referred claims must have payout 0",
        )
    limit = _approval_limit(conn)
    needs_sign_off = payload.decision == "approve" and payload.payout > limit
    new_status = "waiting_for_sign_off" if needs_sign_off else "decided"
    conn.execute(
        """
        UPDATE claims
        SET status = ?,
            decision = ?,
            payout = ?,
            rationale = ?,
            policy_section = ?,
            sign_off_required = ?,
            signed_off = 0,
            signed_off_by = NULL,
            signed_off_at = NULL,
            paid = 0,
            paid_amount = NULL,
            paid_at = NULL,
            decided_at = ?
        WHERE claim_id = ?
        """,
        (
            new_status,
            payload.decision,
            round(payload.payout, CENTS_PRECISION),
            payload.rationale,
            payload.policy_section,
            int(needs_sign_off),
            _utc_now(),
            claim_id,
        ),
    )
    return fetch_claim(conn, claim_id)


def settle_payment(
    conn: sqlite3.Connection, claim_id: str, payload: PayRequest
) -> ClaimDetail:
    """Pay an approved claim after enforcing the handler sign-off rule."""
    row = _require_claim_row(conn, claim_id)
    if row["decision"] != "approve" or row["payout"] is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Claim is not approved for payment",
        )
    if row["paid"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Claim has already been paid",
        )
    approved_payout = round(float(row["payout"]), CENTS_PRECISION)
    requested_amount = round(payload.amount, CENTS_PRECISION)
    if requested_amount != approved_payout:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Payment amount does not match approved payout",
        )
    limit = _approval_limit(conn)
    needs_sign_off = (
        requested_amount > limit
        or approved_payout > limit
        or bool(row["sign_off_required"])
    )
    if needs_sign_off and not row["signed_off"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Payout over $1,000.00 requires handler sign-off",
        )
    conn.execute(
        "UPDATE claims SET paid = 1, paid_amount = ?, paid_at = ? WHERE claim_id = ?",
        (requested_amount, _utc_now(), claim_id),
    )
    return fetch_claim(conn, claim_id)


def approve_sign_off(
    conn: sqlite3.Connection, claim_id: str, payload: SignOffRequest
) -> ClaimDetail:
    """Record a handler sign-off and transition the claim to decided."""
    row = _require_claim_row(conn, claim_id)
    handler = conn.execute(
        "SELECT * FROM handlers WHERE handler_id = ?", (payload.handler_id,)
    ).fetchone()
    if handler is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Handler {payload.handler_id} not found",
        )
    if not handler["can_approve_over_limit"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Handler cannot sign off over the approval limit",
        )
    if row["status"] != "waiting_for_sign_off":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Claim is not waiting for sign-off",
        )
    conn.execute(
        """
        UPDATE claims
        SET status = 'decided',
            signed_off = 1,
            signed_off_by = ?,
            signed_off_at = ?
        WHERE claim_id = ?
        """,
        (payload.handler_id, _utc_now(), claim_id),
    )
    return fetch_claim(conn, claim_id)


def create_agent_run(
    conn: sqlite3.Connection, payload: RunCreateRequest
) -> AgentRunResponse:
    """Create a new queue agent run."""
    run_id = f"RUN-{uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO agent_runs (run_id, cap, target_claim_id, status, started_at)
        VALUES (?, ?, ?, 'in_progress', ?)
        """,
        (run_id, payload.cap, payload.target_claim_id, _utc_now()),
    )
    return fetch_run(conn, run_id)


def update_run_todos(
    conn: sqlite3.Connection, run_id: str, payload: RunTodosReplaceRequest
) -> AgentRunResponse:
    """Replace the to-do items for an existing queue run."""
    fetch_run(conn, run_id)
    conn.execute("DELETE FROM run_todos WHERE run_id = ?", (run_id,))
    conn.executemany(
        """
        INSERT INTO run_todos (run_id, position, claim_id, title, status, note)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (run_id, idx, item.claim_id, item.title, item.status, item.note)
            for idx, item in enumerate(payload.todos)
        ],
    )
    return fetch_run(conn, run_id)


def complete_agent_run(
    conn: sqlite3.Connection, run_id: str, payload: RunFinishRequest
) -> AgentRunResponse:
    """Mark a queue run as completed and store the handler summary."""
    fetch_run(conn, run_id)
    conn.execute(
        """
        UPDATE agent_runs
        SET status = 'completed', summary = ?, finished_at = ?
        WHERE run_id = ?
        """,
        (payload.summary, _utc_now(), run_id),
    )
    return fetch_run(conn, run_id)
