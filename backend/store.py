"""SQLite persistence and explicitly allowlisted business seed data."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from pydantic import JsonValue, TypeAdapter

from backend.instructions import INSTRUCTIONS
from backend.models import Activity, Claim, Money

DATA = Path(__file__).resolve().parents[1] / "data"
SEED_FILES = (
    "company.json",
    "plans.json",
    "policies.json",
    "customers.json",
    "handlers.json",
    "claims.json",
    "policy_wording.md",
)
MONEY = TypeAdapter(Money)
RECORD = TypeAdapter(dict[str, JsonValue])
RECORDS = TypeAdapter(list[dict[str, JsonValue]])


def cents(value: Decimal | str | int) -> int:
    """Validate an exact nonnegative USD amount and return cents."""
    return int(MONEY.validate_python(value) * 100)


def dollars(value: int) -> str:
    """Represent stored cents as an exact USD amount."""
    return str(Decimal(value).scaleb(-2))


def now() -> str:
    return datetime.now(UTC).isoformat()


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with sqlite3.connect(self.path, timeout=30) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection

    def initialize(self) -> None:
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS records (
                    kind TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (kind, id)
                );
                CREATE TABLE IF NOT EXISTS claims (
                    id TEXT PRIMARY KEY, position INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'waiting', thread_id TEXT,
                    run_failed INTEGER NOT NULL DEFAULT 0,
                    decision TEXT, payout_cents INTEGER,
                    sign_off TEXT, payment TEXT
                );
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    claim_id TEXT NOT NULL REFERENCES claims(id),
                    thread_id TEXT NOT NULL, timestamp TEXT NOT NULL,
                    kind TEXT NOT NULL, summary TEXT NOT NULL
                );
            """)
            self._migrate_failure(db)
            if db.execute("SELECT 1 FROM records LIMIT 1").fetchone():
                return
            self._seed(db)

    @staticmethod
    def _migrate_failure(db: sqlite3.Connection) -> None:
        db.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(claims)")}
        if "run_failed" not in columns:
            db.execute(
                "ALTER TABLE claims ADD COLUMN run_failed INTEGER NOT NULL DEFAULT 0"
            )
            db.execute("""UPDATE claims SET run_failed=EXISTS(
                SELECT 1 FROM activity WHERE activity.claim_id=claims.id
                AND activity.thread_id=claims.thread_id AND kind='run_failure'
            )""")

    def _seed(self, db: sqlite3.Connection) -> None:
        sources = {name: (DATA / name).read_text() for name in SEED_FILES}
        company = json.loads(sources["company.json"])
        settings = {
            "currency": company["currency"],
            "payout_approval_limit_cents": cents(str(company["payout_approval_limit"])),
        }
        self.put(db, "settings", "current", settings)
        self.put(db, "plans", "current", json.loads(sources["plans.json"]))
        self.put(db, "wording", "current", {"text": sources["policy_wording.md"]})
        self.put(db, "instructions", "current", {"text": INSTRUCTIONS})
        for kind in ("policies", "customers", "handlers", "claims"):
            records = RECORDS.validate_json(sources[f"{kind}.json"])
            id_key = {
                "policies": "policy_id",
                "customers": "customer_id",
                "handlers": "handler_id",
                "claims": "claim_id",
            }[kind]
            for position, record in enumerate(records):
                record_id = str(record[id_key])
                self.put(db, kind, record_id, record)
                if kind == "claims":
                    db.execute(
                        "INSERT INTO claims(id, position) VALUES (?, ?)",
                        (record_id, position),
                    )

    @staticmethod
    def put(
        db: sqlite3.Connection, kind: str, record_id: str, data: dict[str, JsonValue]
    ) -> None:
        db.execute(
            "INSERT INTO records VALUES (?, ?, ?)", (kind, record_id, json.dumps(data))
        )

    @staticmethod
    def record(
        db: sqlite3.Connection, kind: str, record_id: str
    ) -> dict[str, JsonValue]:
        row = db.execute(
            "SELECT data FROM records WHERE kind=? AND id=?", (kind, record_id)
        ).fetchone()
        if row is None:
            raise LookupError(f"Unknown {kind} record: {record_id}")
        return RECORD.validate_json(row["data"])

    def get_record(self, kind: str, record_id: str) -> dict[str, JsonValue]:
        with self.connect() as db:
            return self.record(db, kind, record_id)

    def records(self, kind: str) -> list[dict[str, JsonValue]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT data FROM records WHERE kind=? ORDER BY rowid", (kind,)
            ).fetchall()
            return [RECORD.validate_json(row["data"]) for row in rows]

    def claim(self, claim_id: str) -> Claim:
        with self.connect() as db:
            source = self.record(db, "claims", claim_id)
            customer = self.record(db, "customers", str(source["customer_id"]))
            row = db.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
            return Claim.model_validate(
                {
                    "claim_id": claim_id,
                    "source": source,
                    "customer_name": customer["name"],
                    "state": row["state"],
                    "thread_id": row["thread_id"],
                    "run_failed": bool(row["run_failed"]),
                    **{
                        key: json.loads(row[key]) if row[key] else None
                        for key in ("decision", "sign_off", "payment")
                    },
                }
            )

    def claims(self) -> list[Claim]:
        with self.connect() as db:
            ids = db.execute("SELECT id FROM claims ORDER BY position").fetchall()
        return [self.claim(row["id"]) for row in ids]

    @staticmethod
    def event(
        db: sqlite3.Connection, claim_id: str, thread_id: str, kind: str, summary: str
    ) -> int:
        cursor = db.execute(
            """INSERT INTO activity(claim_id, thread_id, timestamp, kind, summary)
               VALUES (?, ?, ?, ?, ?)""",
            (claim_id, thread_id, now(), kind, summary),
        )
        return int(cursor.lastrowid or 0)

    def activity(self, claim_id: str) -> list[Activity]:
        with self.connect() as db:
            self.record(db, "claims", claim_id)
            return [
                Activity.model_validate(dict(row))
                for row in db.execute(
                    "SELECT * FROM activity WHERE claim_id=? ORDER BY id", (claim_id,)
                )
            ]
