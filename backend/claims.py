"""The claims queue: reading claims and moving them through their states."""

import json
import sqlite3
from typing import Any

from backend.models import Claim, ClaimSummary
from backend.records import NotFoundError, get_record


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
