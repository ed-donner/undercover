"""Runs of the agent over the queue: the cap, the claims started and the to-do list."""

import json
import sqlite3

from backend import claims
from backend.claims import ClaimRuleError, now
from backend.models import Claim, ClaimSummary, Run, Todo
from backend.records import NotFoundError


def start_run(connection: sqlite3.Connection, cap: int) -> Run:
    """Start a run that may work up to `cap` different claims."""
    cursor = connection.execute(
        "INSERT INTO runs (cap, started_at) VALUES (?, ?)", (cap, now())
    )
    return get_run(connection, cursor.lastrowid or 0)


def run_from_row(row: sqlite3.Row) -> Run:
    """Build a Run from its database row."""
    fields = dict(row)
    fields["todos"] = json.loads(fields["todos"])
    return Run(**fields)


def get_run(connection: sqlite3.Connection, run_id: int) -> Run:
    """Return one run, or raise NotFoundError."""
    row = connection.execute(
        "SELECT * FROM runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError(f"No run {run_id}")
    return run_from_row(row)


def get_latest_run(connection: sqlite3.Connection) -> Run | None:
    """Return the most recent run, or None before the first."""
    row = connection.execute(
        "SELECT * FROM runs ORDER BY run_id DESC LIMIT 1"
    ).fetchone()
    return None if row is None else run_from_row(row)


def set_todos(connection: sqlite3.Connection, run_id: int, todos: list[Todo]) -> Run:
    """Replace a run's to-do list."""
    get_run(connection, run_id)
    connection.execute(
        "UPDATE runs SET todos = ? WHERE run_id = ?",
        (json.dumps([todo.model_dump() for todo in todos]), run_id),
    )
    return get_run(connection, run_id)


def finish_run(connection: sqlite3.Connection, run_id: int, summary: str) -> Run:
    """Record a run's closing summary and when it finished."""
    get_run(connection, run_id)
    connection.execute(
        "UPDATE runs SET summary = ?, finished_at = ? WHERE run_id = ?",
        (summary, now(), run_id),
    )
    return get_run(connection, run_id)


def started_claims(connection: sqlite3.Connection, run_id: int) -> set[str]:
    """Return the ids of the claims a run has started."""
    rows = connection.execute(
        "SELECT claim_id FROM run_claims WHERE run_id = ?", (run_id,)
    ).fetchall()
    return {row["claim_id"] for row in rows}


def start_claim(connection: sqlite3.Connection, run_id: int, claim_id: str) -> Claim:
    """Start a waiting claim as part of a run, refusing a new claim past the cap."""
    run = get_run(connection, run_id)
    started = started_claims(connection, run_id)
    if claim_id not in started and len(started) >= run.cap:
        raise ClaimRuleError(f"Run {run_id} has reached its cap of {run.cap} claims")
    claim = claims.start_claim(connection, claim_id)
    connection.execute(
        "INSERT OR IGNORE INTO run_claims (run_id, claim_id) VALUES (?, ?)",
        (run_id, claim_id),
    )
    return claim


def list_remaining(connection: sqlite3.Connection, run_id: int) -> list[ClaimSummary]:
    """Return the waiting claims a run should still work within its cap."""
    run = get_run(connection, run_id)
    started = started_claims(connection, run_id)
    under_cap = len(started) < run.cap
    return [
        claim
        for claim in claims.list_claims(connection)
        if claim.status == "waiting" and (claim.claim_id in started or under_cap)
    ]
