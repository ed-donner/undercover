"""The SQLite database and its seed from data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent.parent / "data"
INSTRUCTIONS = Path(__file__).parent / "instructions.md"
POLICY_WORDING = DATA / "policy_wording.md"

SCHEMA = """
CREATE TABLE settings (name TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    amount REAL NOT NULL,
    signed_off_by TEXT REFERENCES handlers,
    paid_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def db_path() -> Path:
    """Return the database file, from UNDERCOVER_DB or undercover.db."""
    return Path(os.getenv("UNDERCOVER_DB", "undercover.db"))


def connect() -> sqlite3.Connection:
    """Open a connection to the database."""
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def connection() -> Iterator[sqlite3.Connection]:
    """Yield a connection for one request, then close it."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def load(name: str) -> Any:
    """Read one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed() -> dict[str, int]:
    """Rebuild the database from data/ and return how many records it loaded."""
    db_path().unlink(missing_ok=True)
    claims = load("claims.json")
    policies = load("policies.json")
    customers = load("customers.json")
    handlers = load("handlers.json")
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO settings VALUES (?, ?)",
            [
                ("company", json.dumps(load("company.json"))),
                ("plans", json.dumps(load("plans.json"))),
            ],
        )
        conn.executemany(
            "INSERT INTO customers VALUES (?, ?)",
            [(c["customer_id"], json.dumps(c)) for c in customers],
        )
        conn.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(p["policy_id"], json.dumps(p)) for p in policies],
        )
        conn.executemany(
            "INSERT INTO handlers VALUES (?, ?)",
            [(h["handler_id"], json.dumps(h)) for h in handlers],
        )
        conn.executemany(
            "INSERT INTO claims VALUES (?, ?, 'waiting', ?)",
            [
                (c["claim_id"], position, json.dumps(c))
                for position, c in enumerate(claims)
            ],
        )
    conn.close()
    return {
        "claims": len(claims),
        "policies": len(policies),
        "customers": len(customers),
        "handlers": len(handlers),
    }


def setting(conn: sqlite3.Connection, name: str) -> Any:
    """Read a setting: the company's settings or the plans."""
    row = conn.execute("SELECT data FROM settings WHERE name = ?", (name,)).fetchone()
    return json.loads(row["data"])


def record(conn: sqlite3.Connection, table: str, key: str, value: str) -> Any:
    """Read one JSON record by its id, or None if there is none."""
    row = conn.execute(
        f"SELECT data FROM {table} WHERE {key} = ?",  # noqa: S608
        (value,),
    ).fetchone()
    return json.loads(row["data"]) if row else None
