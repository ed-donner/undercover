"""Read queries for the UnderCover backend."""

import json
import os
import sqlite3
from typing import cast

from fastapi import HTTPException, status

from backend.schemas import (
    AgentInstructionsResponse,
    AgentRunResponse,
    ClaimDetail,
    ClaimDocument,
    ClaimItem,
    ClaimStatus,
    ClaimStep,
    ClaimSummary,
    CurrentRunResponse,
    CustomerAddress,
    CustomerRecord,
    DecisionType,
    DocName,
    DocumentSearchHit,
    DocumentSection,
    DocumentSectionSummary,
    HandlerRecord,
    PolicyPlan,
    PolicyRecord,
    PolicyWordingResponse,
    PreviousClaim,
    RunTodoItem,
    TodoStatus,
    TripInfo,
)

DEFAULT_MODEL = "gemini-2.5-flash"
SNIPPET_LEN = 180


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
        attempts=int(row["attempts"]),
        failure_reason=row["failure_reason"],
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
    """Return read-only queue and claim instructions plus active model settings."""
    return AgentInstructionsResponse(
        queue_instructions=_get_setting(conn, "queue_instructions"),
        claim_instructions=_get_setting(conn, "claim_instructions"),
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


def fetch_document_sections(
    conn: sqlite3.Connection, doc_name: DocName
) -> list[DocumentSectionSummary]:
    """Return the section index for one guidance document."""
    rows = conn.execute(
        """
        SELECT doc_name, section_id, title
        FROM document_sections
        WHERE doc_name = ?
        ORDER BY position ASC
        """,
        (doc_name,),
    ).fetchall()
    return [
        DocumentSectionSummary(
            doc_name=cast(DocName, row["doc_name"]),
            section_id=row["section_id"],
            title=row["title"],
        )
        for row in rows
    ]


def fetch_document_section(
    conn: sqlite3.Connection, doc_name: DocName, section_id: str
) -> DocumentSection:
    """Return the full text of one guidance section, or raise 404."""
    row = conn.execute(
        """
        SELECT doc_name, section_id, title, content
        FROM document_sections
        WHERE doc_name = ? AND section_id = ?
        """,
        (doc_name, section_id),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Section {doc_name}/{section_id} not found",
        )
    return DocumentSection(
        doc_name=cast(DocName, row["doc_name"]),
        section_id=row["section_id"],
        title=row["title"],
        content=row["content"],
    )


def search_document_sections(
    conn: sqlite3.Connection, query: str
) -> list[DocumentSearchHit]:
    """Search policy wording and claims manual sections matching query terms."""
    terms = [term for term in query.lower().split() if term]
    if not terms:
        return []
    rows = conn.execute(
        "SELECT doc_name, section_id, title, content FROM document_sections"
    ).fetchall()
    scored: list[tuple[int, sqlite3.Row]] = []
    for row in rows:
        haystack = f"{row['title']} {row['content']}".lower()
        score = sum(haystack.count(term) for term in terms)
        if score > 0:
            scored.append((score, row))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        DocumentSearchHit(
            doc_name=cast(DocName, row["doc_name"]),
            section_id=row["section_id"],
            title=row["title"],
            snippet=row["content"][:SNIPPET_LEN].replace("\n", " "),
            content=row["content"],
        )
        for _, row in scored[:5]
    ]


def fetch_run(conn: sqlite3.Connection, run_id: str) -> AgentRunResponse:
    """Return one queue run and its to-do items, or raise 404."""
    row = conn.execute(
        "SELECT * FROM agent_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Run {run_id} not found"
        )
    todo_rows = conn.execute(
        "SELECT * FROM run_todos WHERE run_id = ? ORDER BY position ASC", (run_id,)
    ).fetchall()
    return AgentRunResponse(
        run_id=row["run_id"],
        cap=int(row["cap"]),
        target_claim_id=row["target_claim_id"],
        status=row["status"],
        summary=row["summary"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        todos=[
            RunTodoItem(
                id=t["id"],
                run_id=t["run_id"],
                position=int(t["position"]),
                claim_id=t["claim_id"],
                title=t["title"],
                status=cast(TodoStatus, t["status"]),
                note=t["note"],
            )
            for t in todo_rows
        ],
    )


def fetch_current_run(conn: sqlite3.Connection) -> CurrentRunResponse:
    """Return the most recent queue run and its to-do list."""
    row = conn.execute(
        "SELECT run_id FROM agent_runs ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return CurrentRunResponse(run=None)
    return CurrentRunResponse(run=fetch_run(conn, str(row["run_id"])))
