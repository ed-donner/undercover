"""Seed the UnderCover SQLite database from data/ files."""

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from backend.db import get_conn, init_schema

DATA_DIR = Path("data")

QUEUE_INSTRUCTIONS = """\
You are the UnderCover Queue Manager, coordinating UnderCover's claims queue.
Use your tools to inspect waiting claims, plan a to-do list, and delegate each
claim to a fresh claim-handler helper.

Workflow:
1. Call list_waiting_claims to see the waiting claims and their attempt counts.
2. Respect the run's scope (either the single target claim or up to the cap).
3. Call update_todos to publish your plan with one item per claim (`to_do`).
4. Work claims in order:
   - Mark the claim `in_progress` via update_todos.
   - Call work_claim(claim_id) to delegate it to a fresh helper.
   - If the helper decides the claim, mark its to-do item `done` with the summary.
   - If the helper fails, never stop the run. If the claim returned to `waiting`
     (first failure), retry it once; if it becomes `left_for_handler` (second
     failure), mark its to-do item `left_for_handler` and move on.
5. Never work a claim that is already decided, waiting_for_sign_off, or paid.
6. Before finishing, call list_waiting_claims to confirm you have not missed any
   waiting claim within your cap.
7. Finish with a concise summary for the claims handlers."""

CLAIM_INSTRUCTIONS = """\
You are the UnderCover Claim Handler, deciding one travel insurance claim
using UnderCover's policy wording and claims handling manual.

Follow the handling sequence carefully:
1. Call get_claim, get_policy, and get_customer to read the story, items,
   documents, policy plan, add-ons, trip dates, and prior claim history.
2. Use list_sections, search_guidance, and read_section on `policy_wording`
   and `claims_manual` to check the exact rules that apply. Always read:
   - the matching benefit section in `policy_wording` and `claims_manual` Section 5
     (required documents)
   - `claims_manual` Section 7 (interpretation notes: unattended belongings,
     vehicles, pairs and sets, wild animals, accommodation cap, adventure sports,
     pre-existing conditions) and Section 10 (meals without receipts) when relevant
   - `claims_manual` Section 9 (repeat claims: a customer's 3rd claim in 12 months
     must be referred to Special Investigations)
   - `policy_wording` Section 9 (general exclusions) and Section 10 / `claims_manual`
     Section 6 (payout calculation order)
3. Choose one decision:
   - approve: covered by the wording and manual with all required documents on file.
   - decline: excluded, outside trip dates, waiting period unmet, or customer
     states a required step (such as a police report) was never taken.
   - refer: missing required document, story and documents disagree, 3rd claim in
     12 months, or rules still leave a judgment call for a human handler.
4. For approved claims, calculate the exact payout in US dollars:
   - Apply per-item limits (pairs/sets count as one item; Electronics Plus raises
     electronics to $1,200.00) and exclude non-covered lines.
   - Subtract any carrier or third-party payment.
   - Subtract the plan deductible once for Baggage or Emergency Medical.
   - Cap at the benefit maximum (or trip cost for Trip Cancellation/Interruption).
5. Call record_decision with a 2-3 sentence rationale and the section relied on.
6. If approved with payout > $0.00, call pay_claim with that exact amount.
   Payouts over $1,000.00 require handler sign-off and are held automatically."""


def _load_json(filename: str) -> Any:
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))


def parse_markdown_sections(
    doc_name: str, markdown: str
) -> list[tuple[str, str, str, str, int]]:
    """Split a markdown document into indexed sections by `## ` headings."""
    parts = re.split(r"(?m)^## ", markdown)
    sections: list[tuple[str, str, str, str, int]] = []
    if parts[0].strip():
        sections.append((doc_name, "overview", "Overview", parts[0].strip(), 0))
    for index, raw in enumerate(parts[1:], start=1):
        lines = raw.splitlines()
        title = lines[0].strip()
        match = re.match(r"^(\d+)\.", title)
        section_id = f"section-{match.group(1)}" if match else f"section-{index}"
        body = f"## {raw.strip()}"
        sections.append((doc_name, section_id, title, body, index))
    return sections


def _seed_settings(conn: sqlite3.Connection) -> None:
    company = _load_json("company.json")
    wording = (DATA_DIR / "policy_wording.md").read_text(encoding="utf-8")
    manual = (DATA_DIR / "claims_manual.md").read_text(encoding="utf-8")
    rows = [
        ("payout_approval_limit", str(company["payout_approval_limit"])),
        ("policy_wording_version", str(company["policy_wording_version"])),
        ("claims_manual_version", str(company["claims_manual_version"])),
        ("policy_wording", wording),
        ("claims_manual", manual),
        ("queue_instructions", QUEUE_INSTRUCTIONS),
        ("claim_instructions", CLAIM_INSTRUCTIONS),
    ]
    conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", rows)


def _seed_documents(conn: sqlite3.Connection) -> None:
    wording = (DATA_DIR / "policy_wording.md").read_text(encoding="utf-8")
    manual = (DATA_DIR / "claims_manual.md").read_text(encoding="utf-8")
    rows = parse_markdown_sections("policy_wording", wording) + parse_markdown_sections(
        "claims_manual", manual
    )
    conn.executemany(
        """
        INSERT OR REPLACE INTO document_sections (
            doc_name, section_id, title, content, position
        ) VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )


def _seed_plans_and_handlers(conn: sqlite3.Connection) -> None:
    plans_data = _load_json("plans.json")
    conn.executemany(
        "INSERT INTO plans (plan, name, data_json) VALUES (?, ?, ?)",
        [(p["plan"], p["name"], json.dumps(p)) for p in plans_data["plans"]],
    )
    handlers = _load_json("handlers.json")
    conn.executemany(
        """
        INSERT INTO handlers (handler_id, name, role, email, can_approve_over_limit)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (
                h["handler_id"],
                h["name"],
                h["role"],
                h["email"],
                int(h["can_approve_over_limit"]),
            )
            for h in handlers
        ],
    )


def _seed_customers_and_policies(conn: sqlite3.Connection) -> None:
    customers = _load_json("customers.json")
    conn.executemany(
        """
        INSERT INTO customers (
            customer_id, name, email, phone, date_of_birth,
            address_json, customer_since, previous_claims_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                c["customer_id"],
                c["name"],
                c["email"],
                c["phone"],
                c["date_of_birth"],
                json.dumps(c["address"]),
                c["customer_since"],
                json.dumps(c["previous_claims"]),
            )
            for c in customers
        ],
    )
    policies = _load_json("policies.json")
    conn.executemany(
        """
        INSERT INTO policies (
            policy_id, customer_id, plan, add_ons_json, purchased_on,
            sold_through, trip_json, travelers_json, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                p["policy_id"],
                p["customer_id"],
                p["plan"],
                json.dumps(p["add_ons"]),
                p["purchased_on"],
                p["sold_through"],
                json.dumps(p["trip"]),
                json.dumps(p["travelers"]),
                p["status"],
            )
            for p in policies
        ],
    )


def _seed_claims(conn: sqlite3.Connection) -> None:
    claims = _load_json("claims.json")
    conn.executemany(
        """
        INSERT INTO claims (
            position, claim_id, policy_id, customer_id, claim_type,
            submitted_on, incident_date, incident_location, summary,
            story, items_json, documents_json, amount_claimed, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                index,
                c["claim_id"],
                c["policy_id"],
                c["customer_id"],
                c["claim_type"],
                c["submitted_on"],
                c["incident_date"],
                c["incident_location"],
                c["summary"],
                c["story"],
                json.dumps(c["items"]),
                json.dumps(c["documents"]),
                float(c["amount_claimed"]),
                "waiting",
            )
            for index, c in enumerate(claims)
        ],
    )


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate tables from data/ if claims have not yet been seeded."""
    count = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    if count > 0:
        doc_count = conn.execute("SELECT COUNT(*) FROM document_sections").fetchone()[0]
        if doc_count == 0:
            _seed_settings(conn)
            _seed_documents(conn)
        return
    _seed_settings(conn)
    _seed_documents(conn)
    _seed_plans_and_handlers(conn)
    _seed_customers_and_policies(conn)
    _seed_claims(conn)


def ensure_database() -> None:
    """Ensure the SQLite schema exists and seed data is loaded."""
    with get_conn() as conn:
        init_schema(conn)
        seed_database(conn)


def reset_database() -> None:
    """Clear all runtime tables and reseed from data/."""
    with get_conn() as conn:
        init_schema(conn)
        for table in (
            "agent_steps",
            "run_todos",
            "agent_runs",
            "claims",
            "policies",
            "customers",
            "handlers",
            "plans",
            "document_sections",
            "settings",
        ):
            conn.execute(f"DELETE FROM {table}")  # noqa: S608
        seed_database(conn)


if __name__ == "__main__":
    reset_database()
    print("Database reset and seeded from data/.")
