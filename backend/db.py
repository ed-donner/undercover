"""The UnderCover database: SQLite, seeded from the business data in data/."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DEFAULT_DB = ROOT / "backend" / "undercover.db"

SCHEMA = """
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS plans;
DROP TABLE IF EXISTS add_ons;
DROP TABLE IF EXISTS handlers;
DROP TABLE IF EXISTS settings;
DROP TABLE IF EXISTS documents;
DROP TABLE IF EXISTS decisions;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS steps;

CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    customer_id TEXT NOT NULL,
    policy_id TEXT NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE plans (plan TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE add_ons (add_on TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE documents (name TEXT PRIMARY KEY, content TEXT NOT NULL);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    signed_off_by TEXT,
    signed_off_at TEXT
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def db_path() -> Path:
    """Return the database file, from UNDERCOVER_DB or the default."""
    return Path(os.getenv("UNDERCOVER_DB") or DEFAULT_DB)


def connect() -> sqlite3.Connection:
    """Open a connection that returns rows by column name."""
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """Give one request its own connection."""
    with closing(connect()) as conn:
        yield conn


def load(name: str) -> Any:
    """Load one JSON seed file."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed() -> dict[str, int]:
    """Recreate every table and load the seed data, returning the counts."""
    claims = load("claims.json")
    policies = load("policies.json")
    customers = load("customers.json")
    plans = load("plans.json")
    handlers = load("handlers.json")
    company = load("company.json")
    wording = (DATA / "policy_wording.md").read_text(encoding="utf-8")

    with closing(connect()) as conn, conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO claims VALUES (?, ?, ?, ?, 'waiting', ?)",
            [
                (c["claim_id"], i, c["customer_id"], c["policy_id"], json.dumps(c))
                for i, c in enumerate(claims)
            ],
        )
        conn.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(p["policy_id"], json.dumps(p)) for p in policies],
        )
        conn.executemany(
            "INSERT INTO customers VALUES (?, ?)",
            [(c["customer_id"], json.dumps(c)) for c in customers],
        )
        conn.executemany(
            "INSERT INTO plans VALUES (?, ?)",
            [(p["plan"], json.dumps(p)) for p in plans["plans"]],
        )
        conn.executemany(
            "INSERT INTO add_ons VALUES (?, ?)",
            [(a["add_on"], json.dumps(a)) for a in plans["add_ons"]],
        )
        conn.executemany(
            "INSERT INTO handlers VALUES (?, ?)",
            [(h["handler_id"], json.dumps(h)) for h in handlers],
        )
        conn.executemany(
            "INSERT INTO settings VALUES (?, ?)",
            [(k, json.dumps(v)) for k, v in company.items()],
        )
        conn.execute("INSERT INTO documents VALUES ('policy_wording', ?)", (wording,))
    return {
        "claims": len(claims),
        "policies": len(policies),
        "customers": len(customers),
        "plans": len(plans["plans"]),
        "handlers": len(handlers),
    }


def ensure_db() -> None:
    """Create and seed the database if it doesn't exist yet."""
    if not db_path().exists():
        seed()
