"""SQLite connection and schema management for UnderCover."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB_PATH = Path("data/undercover.db")


def db_path() -> Path:
    """Return the active SQLite database path."""
    configured = os.getenv("UNDERCOVER_DB")
    return Path(configured) if configured else DEFAULT_DB_PATH


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield an open SQLite connection that commits on exit and closes."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_claim_columns(conn: sqlite3.Connection) -> None:
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(claims)").fetchall()}
    if "attempts" not in cols:
        conn.execute(
            "ALTER TABLE claims ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0"
        )
    if "failure_reason" not in cols:
        conn.execute("ALTER TABLE claims ADD COLUMN failure_reason TEXT")


def init_schema(conn: sqlite3.Connection) -> None:
    """Create database tables if they do not already exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS plans (
            plan TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            data_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS handlers (
            handler_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            email TEXT NOT NULL,
            can_approve_over_limit INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            customer_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            date_of_birth TEXT NOT NULL,
            address_json TEXT NOT NULL,
            customer_since TEXT NOT NULL,
            previous_claims_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS policies (
            policy_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            plan TEXT NOT NULL,
            add_ons_json TEXT NOT NULL,
            purchased_on TEXT NOT NULL,
            sold_through TEXT NOT NULL,
            trip_json TEXT NOT NULL,
            travelers_json TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS claims (
            position INTEGER NOT NULL,
            claim_id TEXT PRIMARY KEY,
            policy_id TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            claim_type TEXT NOT NULL,
            submitted_on TEXT NOT NULL,
            incident_date TEXT NOT NULL,
            incident_location TEXT NOT NULL,
            summary TEXT NOT NULL,
            story TEXT NOT NULL,
            items_json TEXT NOT NULL,
            documents_json TEXT NOT NULL,
            amount_claimed REAL NOT NULL,
            status TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            failure_reason TEXT,
            decision TEXT,
            payout REAL,
            rationale TEXT,
            policy_section TEXT,
            sign_off_required INTEGER NOT NULL DEFAULT 0,
            signed_off INTEGER NOT NULL DEFAULT 0,
            signed_off_by TEXT,
            signed_off_at TEXT,
            paid INTEGER NOT NULL DEFAULT 0,
            paid_amount REAL,
            paid_at TEXT,
            decided_at TEXT
        );

        CREATE TABLE IF NOT EXISTS agent_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_id TEXT NOT NULL,
            step_type TEXT NOT NULL,
            summary TEXT NOT NULL,
            detail TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS document_sections (
            doc_name TEXT NOT NULL,
            section_id TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            position INTEGER NOT NULL,
            PRIMARY KEY (doc_name, section_id)
        );

        CREATE TABLE IF NOT EXISTS agent_runs (
            run_id TEXT PRIMARY KEY,
            cap INTEGER NOT NULL,
            target_claim_id TEXT NOT NULL,
            status TEXT NOT NULL,
            summary TEXT,
            started_at TEXT NOT NULL,
            finished_at TEXT
        );

        CREATE TABLE IF NOT EXISTS run_todos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            position INTEGER NOT NULL,
            claim_id TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL,
            note TEXT NOT NULL
        );
        """
    )
    _ensure_claim_columns(conn)
