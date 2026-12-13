"""SQLite storage, seeded from the business data in data/."""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parent.parent / "data"
DEFAULT_DB = Path(__file__).resolve().parent / "undercover.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    kind TEXT NOT NULL, key TEXT NOT NULL, data TEXT NOT NULL,
    PRIMARY KEY (kind, key)
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY, data TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'waiting',
    decision TEXT, signed_off_by TEXT,
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT, claim_id TEXT NOT NULL,
    kind TEXT NOT NULL, text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    claim_id TEXT PRIMARY KEY, amount REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL,
    cap INTEGER NOT NULL, todos TEXT NOT NULL DEFAULT '[]', summary TEXT
);
"""

RECORD_FILES = {
    "policy": ("policies.json", "policy_id"),
    "customer": ("customers.json", "customer_id"),
    "handler": ("handlers.json", "handler_id"),
}


def load(name: str) -> Any:
    """Read one JSON file from data/."""
    return json.loads((DATA / name).read_text())


def path() -> Path:
    """Return the database file named by UNDERCOVER_DB, or the default."""
    return Path(os.environ.get("UNDERCOVER_DB", str(DEFAULT_DB)))


def connect() -> sqlite3.Connection:
    """Open the database named by UNDERCOVER_DB and seed it when it is empty."""
    conn = sqlite3.connect(path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    if not conn.execute("SELECT 1 FROM claims").fetchone():
        seed(conn)
    return conn


def seed(conn: sqlite3.Connection) -> None:
    """Load the claims, policies, customers, handlers and plans."""
    for kind, (file, id_field) in RECORD_FILES.items():
        for row in load(file):
            conn.execute(
                "INSERT INTO records VALUES (?, ?, ?)",
                (kind, row[id_field], json.dumps(row)),
            )
    for plan in load("plans.json")["plans"]:
        conn.execute(
            "INSERT INTO records VALUES ('plan', ?, ?)",
            (plan["plan"], json.dumps(plan)),
        )
    for claim in load("claims.json"):
        claim.pop("status")
        conn.execute(
            "INSERT INTO claims (claim_id, data) VALUES (?, ?)",
            (claim["claim_id"], json.dumps(claim)),
        )
    conn.commit()
