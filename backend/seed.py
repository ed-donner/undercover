"""Seed the UnderCover SQLite database from data/ files."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.db import get_conn, init_schema

DATA_DIR = Path("data")

DEFAULT_AGENT_INSTRUCTIONS = """\
You are the UnderCover Agent, a claims handler at UnderCover Travel Insurance.
Work the claim you are given carefully and accurately using only the tools provided.

For every claim:
1. Call get_claim to read the claim story, claimed items, and attached documents.
2. Call get_policy and get_customer for the plan, add-ons, trip dates, and history.
3. Call get_policy_wording to verify coverage rules, exclusions, and limits.
4. Decide whether to approve, decline, or refer:
   - approve: the wording covers the claim and required documents are attached.
   - decline: the wording does not cover the claim or an exclusion applies.
   - refer: a handler must review it because a required document is missing,
     the story and documents disagree, or the wording does not settle it.
5. For approved claims, calculate the payout in US dollars per Section 10:
   - Apply per-item limits (including Electronics Plus and pair-or-set rules).
   - Subtract anything paid by a carrier or another party.
   - Subtract the plan deductible once for Baggage or Emergency Medical.
   - Cap the payout at the benefit maximum.
6. Call record_decision with a 2-3 sentence rationale and the policy section.
7. If approved with a payout over $0.00, call pay_claim with that amount.
   Payouts over $1,000.00 require handler sign-off and are held automatically."""


def _load_json(filename: str) -> Any:
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))


def _seed_settings(conn: sqlite3.Connection) -> None:
    company = _load_json("company.json")
    wording = (DATA_DIR / "policy_wording.md").read_text(encoding="utf-8")
    rows = [
        ("payout_approval_limit", str(company["payout_approval_limit"])),
        ("policy_wording_version", str(company["policy_wording_version"])),
        ("policy_wording", wording),
        ("agent_instructions", DEFAULT_AGENT_INSTRUCTIONS),
    ]
    conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", rows)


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
        return
    _seed_settings(conn)
    _seed_plans_and_handlers(conn)
    _seed_customers_and_policies(conn)
    _seed_claims(conn)


def ensure_database() -> None:
    """Ensure the SQLite schema exists and seed data is loaded."""
    with get_conn() as conn:
        init_schema(conn)
        seed_database(conn)
