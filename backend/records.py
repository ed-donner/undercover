"""Reading UnderCover's records: policies, customers, plans, handlers and texts."""

import json
import sqlite3
from pathlib import Path
from typing import Any

INSTRUCTIONS_DIR = Path(__file__).resolve().parent / "instructions"


class NotFoundError(Exception):
    """A record the request names does not exist."""


def get_record(connection: sqlite3.Connection, kind: str, record_id: str) -> Any:
    """Return one record, or raise NotFoundError."""
    row = connection.execute(
        "SELECT data FROM records WHERE kind = ? AND record_id = ?", (kind, record_id)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"No {kind} {record_id}")
    return json.loads(row["data"])


def list_records(connection: sqlite3.Connection, kind: str) -> list[dict[str, Any]]:
    """Return every record of one kind, in id order."""
    rows = connection.execute(
        "SELECT data FROM records WHERE kind = ? ORDER BY record_id", (kind,)
    ).fetchall()
    return [json.loads(row["data"]) for row in rows]


def policy_with_plan(connection: sqlite3.Connection, policy_id: str) -> dict[str, Any]:
    """Return a policy with its plan's limits and the details of its add-ons."""
    policy = get_record(connection, "policy", policy_id)
    plans = get_record(connection, "plans", "plans")
    plan = next(plan for plan in plans["plans"] if plan["plan"] == policy["plan"])
    add_ons = [a for a in plans["add_ons"] if a["add_on"] in policy["add_ons"]]
    return {
        **policy,
        "plan_details": plan,
        "deductible_applies_to": plans["deductible_applies_to"],
        "add_on_details": add_ons,
    }


def approval_limit(connection: sqlite3.Connection) -> float:
    """Return the payout above which a handler must sign off."""
    return get_record(connection, "company", "company")["payout_approval_limit"]


def instructions(name: str) -> str:
    """Return one set of the agent's instructions: queue or claim."""
    return (INSTRUCTIONS_DIR / f"{name}.md").read_text(encoding="utf-8")
