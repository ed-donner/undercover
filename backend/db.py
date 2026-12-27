"""The UnderCover database, in SQLite."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

SCHEMA = """
DROP TABLE IF EXISTS runs;
DROP TABLE IF EXISTS reads;
DROP TABLE IF EXISTS steps;
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS handlers;

CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    customer_id TEXT NOT NULL,
    record TEXT NOT NULL,
    status TEXT NOT NULL,
    decision TEXT,
    payout REAL,
    reason TEXT,
    policy_section TEXT,
    decided_at TEXT,
    signed_off_by TEXT,
    signed_off_at TEXT,
    paid_amount REAL,
    paid_at TEXT,
    failures INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims (claim_id),
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE reads (
    read_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims (claim_id),
    document TEXT NOT NULL,
    section INTEGER NOT NULL,
    title TEXT NOT NULL,
    read_at TEXT NOT NULL
);
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    max_claims INTEGER NOT NULL,
    todos TEXT NOT NULL,
    summary TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
"""


def path() -> Path:
    """Return the database file, from UNDERCOVER_DB or undercover.db by default."""
    return Path(os.getenv("UNDERCOVER_DB", "undercover.db"))


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database for one unit of work, committed when it ends."""
    connection = sqlite3.connect(path())
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def now() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def one(connection: sqlite3.Connection, query: str, key: str) -> sqlite3.Row:
    """Return the row the query finds for the key, or answer 404."""
    row = connection.execute(query, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{key} not found")
    return row


def record(connection: sqlite3.Connection, query: str, key: str) -> dict[str, object]:
    """Return the JSON record the query finds for the key, or answer 404."""
    return json.loads(one(connection, query, key)["record"])
