"""The UnderCover database: SQLite, at the path in UNDERCOVER_DB."""

import os
import sqlite3
from collections.abc import Iterator

DEFAULT_DB_PATH = "backend/undercover.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    data TEXT NOT NULL,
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
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    summary TEXT,
    todos TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS run_claims (
    run_id INTEGER NOT NULL,
    claim_id TEXT NOT NULL,
    PRIMARY KEY (run_id, claim_id)
);
CREATE TABLE IF NOT EXISTS records (
    kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (kind, record_id)
);
"""


def db_path() -> str:
    """Return the database file path from UNDERCOVER_DB, or the default."""
    return os.getenv("UNDERCOVER_DB", DEFAULT_DB_PATH)


TABLES = ["claims", "steps", "runs", "run_claims", "records"]


def connect() -> sqlite3.Connection:
    """Open the database with rows as dictionaries and the tables in place."""
    connection = sqlite3.connect(db_path(), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def get_db() -> Iterator[sqlite3.Connection]:
    """Give a request its own connection, committed and closed afterwards."""
    connection = connect()
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()
