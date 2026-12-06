"""The UnderCover database: SQLite, seeded from data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent.parent / "data"

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    customer_id TEXT NOT NULL,
    record TEXT NOT NULL,
    status TEXT NOT NULL,
    thread_id TEXT,
    decision TEXT,
    payout REAL,
    reason TEXT,
    policy_section TEXT,
    decided_at TEXT,
    signed_off_by TEXT,
    signed_off_at TEXT,
    paid_amount REAL,
    paid_at TEXT
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE plans (plan TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def db_path() -> Path:
    """Return the database's path, from UNDERCOVER_DB or the default."""
    return Path(os.getenv("UNDERCOVER_DB", "undercover.db"))


def connect() -> sqlite3.Connection:
    """Open the database with rows that read like dicts."""
    db = sqlite3.connect(db_path(), check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def get_db() -> Iterator[sqlite3.Connection]:
    """Give a request its own connection, committed when it succeeds."""
    db = connect()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def load(name: str) -> Any:
    """Read a JSON file from data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def records(rows: list[dict[str, Any]], key: str) -> list[tuple[str, str]]:
    """Pair each record's key with the record as JSON."""
    return [(row[key], json.dumps(row)) for row in rows]


def seed() -> dict[str, int]:
    """Rebuild the database from data/, without the answer key or the security claim."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    claims = load("claims.json")
    plans = load("plans.json")
    settings = {
        "company": load("company.json"),
        "add_ons": plans["add_ons"],
        "deductible_applies_to": plans["deductible_applies_to"],
        "policy_wording": (DATA / "policy_wording.md").read_text(encoding="utf-8"),
    }
    db = connect()
    with db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO claims (claim_id, position, customer_id, record, status)"
            " VALUES (?, ?, ?, ?, 'waiting')",
            [
                (claim["claim_id"], position, claim["customer_id"], json.dumps(claim))
                for position, claim in enumerate(claims, start=1)
            ],
        )
        tables = {
            "policies": records(load("policies.json"), "policy_id"),
            "customers": records(load("customers.json"), "customer_id"),
            "handlers": records(load("handlers.json"), "handler_id"),
            "plans": records(plans["plans"], "plan"),
            "settings": [(key, json.dumps(value)) for key, value in settings.items()],
        }
        for table, rows in tables.items():
            db.executemany(f"INSERT INTO {table} VALUES (?, ?)", rows)  # noqa: S608
    db.close()
    return {
        "claims": len(claims),
        "policies": len(tables["policies"]),
        "customers": len(tables["customers"]),
    }


def setting(db: sqlite3.Connection, key: str) -> Any:
    """Read one of the company's settings."""
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"])
