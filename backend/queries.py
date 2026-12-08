"""Read queries for the UnderCover backend."""

import json
import os
import sqlite3
from typing import cast

from fastapi import HTTPException

from backend.schemas import (
    AgentInstructionsResponse,
    ClaimDetail,
    ClaimDocument,
    ClaimItem,
    ClaimStatus,
    ClaimStep,
    ClaimSummary,
    CustomerAddress,
    CustomerRecord,
    DecisionType,
    HandlerRecord,
    PolicyPlan,
    PolicyRecord,
    PolicyWordingResponse,
    PreviousClaim,
    TripInfo,
)

DEFAULT_MODEL = "openai/gpt-6-luna"


def _row_to_summary(row: sqlite3.Row) -> ClaimSummary:
    return ClaimSummary(
        claim_id=row["claim_id"],
        policy_id=row["policy_id"],
        customer_id=row["customer_id"],
        claim_type=row["claim_type"],
        submitted_on=row["submitted_on"],
        incident_date=row["incident_date"],
        incident_location=row["incident_location"],
        summary=row["summary"],
        amount_claimed=row["amount_claimed"],
        status=cast(ClaimStatus, row["status"]),
        decision=cast(DecisionType | None, row["decision"]),
        payout=row["payout"],
        sign_off_required=bool(row["sign_off_required"]),
        signed_off=bool(row["signed_off"]),
        paid=bool(row["paid"]),
    )


def fetch_claims(conn: sqlite3.Connection) -> list[ClaimSummary]:
    """Return all claims in queue order."""
    rows = conn.execute("SELECT * FROM claims ORDER BY position ASC").fetchall()
    return [_row_to_summary(row) for row in rows]


def fetch_policy(conn: sqlite3.Connection, policy_id: str) -> PolicyRecord:
    """Return a policy with its plan limits, or raise 404."""
    row = conn.execute(
        "SELECT * FROM policies WHERE policy_id = ?", (policy_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Policy {policy_id} not found")
    plan_row = conn.execute(
        "SELECT data_json FROM plans WHERE plan = ?", (row["plan"],)
    ).fetchone()
    if plan_row is None:
        raise HTTPException(status_code=404, detail=f"Plan {row['plan']} not found")
    return PolicyRecord(
        policy_id=row["policy_id"],
        customer_id=row["customer_id"],
        plan=row["plan"],
        plan_details=PolicyPlan(**json.loads(plan_row["data_json"])),
        add_ons=json.loads(row["add_ons_json"]),
        purchased_on=row["purchased_on"],
        sold_through=row["sold_through"],
        trip=TripInfo(**json.loads(row["trip_json"])),
        travelers=json.loads(row["travelers_json"]),
        status=row["status"],
    )


def fetch_customer(conn: sqlite3.Connection, customer_id: str) -> CustomerRecord:
    """Return a customer record and prior claims, or raise 404."""
    row = conn.execute(
        "SELECT * FROM customers WHERE customer_id = ?", (customer_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    previous = [PreviousClaim(**c) for c in json.loads(row["previous_claims_json"])]
    return CustomerRecord(
        customer_id=row["customer_id"],
        name=row["name"],
        email=row["email"],
        phone=row["phone"],
        date_of_birth=row["date_of_birth"],
        address=CustomerAddress(**json.loads(row["address_json"])),
        customer_since=row["customer_since"],
        previous_claims=previous,
    )


def fetch_steps(conn: sqlite3.Connection, claim_id: str) -> list[ClaimStep]:
    """Return recorded agent steps for a claim in chronological order."""
    rows = conn.execute(
        "SELECT * FROM agent_steps WHERE claim_id = ? ORDER BY id ASC", (claim_id,)
    ).fetchall()
    return [
        ClaimStep(
            id=row["id"],
            claim_id=row["claim_id"],
            step_type=row["step_type"],
            summary=row["summary"],
            detail=row["detail"],
            created_at=row["created_at"],
        )
        for row in rows
    ]


def fetch_claim(conn: sqlite3.Connection, claim_id: str) -> ClaimDetail:
    """Return a full claim with policy, customer, and steps, or raise 404."""
    row = conn.execute(
        "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    summary = _row_to_summary(row)
    return ClaimDetail(
        **summary.model_dump(),
        story=row["story"],
        items=[ClaimItem(**item) for item in json.loads(row["items_json"])],
        documents=[ClaimDocument(**doc) for doc in json.loads(row["documents_json"])],
        rationale=row["rationale"],
        policy_section=row["policy_section"],
        signed_off_by=row["signed_off_by"],
        signed_off_at=row["signed_off_at"],
        paid_amount=row["paid_amount"],
        paid_at=row["paid_at"],
        decided_at=row["decided_at"],
        policy=fetch_policy(conn, row["policy_id"]),
        customer=fetch_customer(conn, row["customer_id"]),
        steps=fetch_steps(conn, claim_id),
    )


def _get_setting(conn: sqlite3.Connection, key: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Setting {key} not found")
    return str(row["value"])


def fetch_policy_wording(conn: sqlite3.Connection) -> PolicyWordingResponse:
    """Return the active policy wording text and version."""
    return PolicyWordingResponse(
        version=_get_setting(conn, "policy_wording_version"),
        content=_get_setting(conn, "policy_wording"),
    )


def fetch_agent_instructions(conn: sqlite3.Connection) -> AgentInstructionsResponse:
    """Return the read-only agent instructions, active model, and approval limit."""
    return AgentInstructionsResponse(
        instructions=_get_setting(conn, "agent_instructions"),
        model=os.getenv("MODEL_NAME") or DEFAULT_MODEL,
        payout_approval_limit=float(_get_setting(conn, "payout_approval_limit")),
    )


def fetch_handlers(conn: sqlite3.Connection) -> list[HandlerRecord]:
    """Return all claims handlers."""
    rows = conn.execute("SELECT * FROM handlers ORDER BY handler_id ASC").fetchall()
    return [
        HandlerRecord(
            handler_id=row["handler_id"],
            name=row["name"],
            role=row["role"],
            email=row["email"],
            can_approve_over_limit=bool(row["can_approve_over_limit"]),
        )
        for row in rows
    ]
