"""The UnderCover database: SQLite, seeded from the business data in data/."""

import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"

# The only files the backend reads from data/. Never data/evals/ or data/security/.
SEED_FILES = {
    "claims": DATA / "claims.json",
    "policies": DATA / "policies.json",
    "customers": DATA / "customers.json",
    "handlers": DATA / "handlers.json",
    "plans": DATA / "plans.json",
    "company": DATA / "company.json",
}
POLICY_WORDING = DATA / "policy_wording.md"
INSTRUCTIONS = Path(__file__).parent / "instructions.md"
SEEDING = threading.Lock()

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    state TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE reference (name TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    reasons TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE sign_offs (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    handler_id TEXT NOT NULL REFERENCES handlers,
    signed_off_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def path() -> Path:
    """Return the database file, from UNDERCOVER_DB or undercover.db at the root."""
    return Path(os.getenv("UNDERCOVER_DB", str(ROOT / "undercover.db")))


def now() -> str:
    """Return the current time in UTC as an ISO 8601 string."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def load(name: str) -> Any:
    """Load one of the seed files."""
    return json.loads(SEED_FILES[name].read_text(encoding="utf-8"))


def seed(db: Path) -> int:
    """Create the database afresh from data/ and return the number of claims."""
    db.unlink(missing_ok=True)
    claims = load("claims")
    conn = sqlite3.connect(db)
    with conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO claims VALUES (?, ?, ?, ?, 'waiting', ?)",
            [
                (c["claim_id"], i, c["policy_id"], c["customer_id"], json.dumps(c))
                for i, c in enumerate(claims)
            ],
        )
        for table, key in [
            ("policies", "policy_id"),
            ("customers", "customer_id"),
            ("handlers", "handler_id"),
        ]:
            conn.executemany(
                f"INSERT INTO {table} VALUES (?, ?)",  # noqa: S608
                [(r[key], json.dumps(r)) for r in load(table)],
            )
        conn.executemany(
            "INSERT INTO reference VALUES (?, ?)",
            [(name, json.dumps(load(name))) for name in ("plans", "company")],
        )
    conn.close()
    return len(claims)


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Open the database, seeding it first if it is missing, for one transaction."""
    db = path()
    with SEEDING:
        if not db.exists():
            seed(db)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()
