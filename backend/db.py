"""The UnderCover database: SQLite, seeded from the business data in data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB = Path(__file__).resolve().parent / "undercover.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS policies (policy_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers (customer_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plans (plan TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS add_ons (add_on TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS handlers (handler_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (
    claim_id TEXT PRIMARY KEY, decision TEXT NOT NULL, payout_cents INTEGER NOT NULL,
    calculation TEXT NOT NULL, reason TEXT NOT NULL, policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS payments (
    claim_id TEXT PRIMARY KEY, amount_cents INTEGER NOT NULL, paid_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sign_offs (
    claim_id TEXT PRIMARY KEY, handler_id TEXT NOT NULL, signed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL,
    recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS failures (
    failure_id INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL, reason TEXT NOT NULL, failed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, cap INTEGER NOT NULL, status TEXT NOT NULL,
    todos TEXT NOT NULL, summary TEXT NOT NULL, started_at TEXT NOT NULL,
    finished_at TEXT);
CREATE TABLE IF NOT EXISTS usage (
    usage_id INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT NOT NULL,
    seconds REAL NOT NULL, model_calls INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL, cost_eur REAL, usd_per_eur REAL);
CREATE TABLE IF NOT EXISTS reads (
    read_id INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL, section_id TEXT NOT NULL, read_at TEXT NOT NULL);
"""

DROP = """
DROP TABLE IF EXISTS claims; DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers; DROP TABLE IF EXISTS plans;
DROP TABLE IF EXISTS add_ons; DROP TABLE IF EXISTS handlers;
DROP TABLE IF EXISTS decisions; DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS sign_offs; DROP TABLE IF EXISTS steps;
DROP TABLE IF EXISTS failures; DROP TABLE IF EXISTS runs;
DROP TABLE IF EXISTS reads; DROP TABLE IF EXISTS usage;
"""

RESTARTED = "The backend restarted before the run finished."


def now() -> str:
    """Return the time now in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def read_data(name: str) -> Any:
    """Read one JSON file from data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def db_path() -> str:
    """Return the database file: UNDERCOVER_DB if set, else backend/undercover.db."""
    return os.environ.get("UNDERCOVER_DB", str(DEFAULT_DB))


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success and always close it."""
    db = sqlite3.connect(db_path())
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def seed(db: sqlite3.Connection) -> None:
    """Load the queue and the records from data/, leaving out the evaluation sets.

    Each item gets the goods type ids it was given when the claim was entered,
    from the goods register; an item that is not goods, such as a meal, has none.
    """
    claims = read_data("claims.json")
    entered = read_data("goods_types.json")["claim_items"]
    for claim in claims:
        del claim["status"]
        for item in claim["items"]:
            types = entered.get(claim["claim_id"], {})
            item["goods_types"] = types.get(item["description"], [])
    plans = read_data("plans.json")
    db.executemany(
        "INSERT INTO claims VALUES (?, 'waiting', ?)",
        [(c["claim_id"], json.dumps(c)) for c in claims],
    )
    db.executemany(
        "INSERT INTO policies VALUES (?, ?)",
        [(p["policy_id"], json.dumps(p)) for p in read_data("policies.json")],
    )
    db.executemany(
        "INSERT INTO customers VALUES (?, ?)",
        [(c["customer_id"], json.dumps(c)) for c in read_data("customers.json")],
    )
    db.executemany(
        "INSERT INTO plans VALUES (?, ?)",
        [
            (
                p["plan"],
                json.dumps(
                    p | {"deductible_applies_to": plans["deductible_applies_to"]}
                ),
            )
            for p in plans["plans"]
        ],
    )
    db.executemany(
        "INSERT INTO add_ons VALUES (?, ?)",
        [(a["add_on"], json.dumps(a)) for a in plans["add_ons"]],
    )
    db.executemany(
        "INSERT INTO handlers VALUES (?, ?)",
        [(h["handler_id"], json.dumps(h)) for h in read_data("handlers.json")],
    )


def start_up(db: sqlite3.Connection) -> None:
    """Create the tables, seed an empty database and tidy up after a restart.

    Runs happen inside the backend and do not survive a restart, so claims left
    in progress go back to the queue and runs left running are marked failed.
    """
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 0:
        seed(db)
    db.execute("UPDATE claims SET status = 'waiting' WHERE status = 'in_progress'")
    db.execute(
        "UPDATE runs SET status = 'failed', summary = ?, finished_at = ?"
        " WHERE status = 'running'",
        (RESTARTED, now()),
    )


def reset(db: sqlite3.Connection) -> None:
    """Drop every table and seed the database afresh."""
    db.executescript(DROP)
    db.executescript(SCHEMA)
    seed(db)
