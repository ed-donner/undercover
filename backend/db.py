"""The SQLite database that holds UnderCover's records."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

SCHEMA = """
DROP TABLE IF EXISTS documents;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS steps;

CREATE TABLE documents (
    name TEXT PRIMARY KEY,
    content TEXT NOT NULL
);

CREATE TABLE policies (
    policy_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL,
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

CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def path() -> str:
    """Return the database file, from UNDERCOVER_DB or undercover.db by default."""
    return os.getenv("UNDERCOVER_DB", "undercover.db")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database, commit on success and always close."""
    connection = sqlite3.connect(path())
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def reset(connection: sqlite3.Connection) -> None:
    """Drop and recreate every table."""
    connection.executescript(SCHEMA)


def is_seeded() -> bool:
    """Say whether the database already holds the claims queue."""
    with connect() as connection:
        found = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'claims'"
        ).fetchone()
        return found is not None and bool(
            connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
        )
