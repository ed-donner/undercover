"""Load UnderCover's records from data/ into the database.

Only the files named here are read. The handlers' decisions in data/evals/
and the security claim are never loaded.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.db import SCHEMA, TABLES, connect

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SEED_FILES = [
    "claims.json",
    "policies.json",
    "customers.json",
    "plans.json",
    "handlers.json",
    "company.json",
    "policy_wording.md",
    "claims_manual.md",
]


def read_data(name: str) -> Any:
    """Read one seed file from data/, parsing JSON files."""
    text = (DATA_DIR / name).read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else text


def save_record(
    connection: sqlite3.Connection, kind: str, record_id: str, data: Any
) -> None:
    """Store one record as JSON under its kind and id."""
    connection.execute(
        "INSERT INTO records (kind, record_id, data) VALUES (?, ?, ?)",
        (kind, record_id, json.dumps(data)),
    )


def seed(connection: sqlite3.Connection) -> None:
    """Replace everything in the database with the records in data/."""
    connection.executescript(
        "".join(f"DROP TABLE IF EXISTS {table};" for table in TABLES) + SCHEMA
    )
    for position, claim in enumerate(read_data("claims.json")):
        connection.execute(
            "INSERT INTO claims (claim_id, position, data, status) VALUES (?, ?, ?, ?)",
            (claim["claim_id"], position, json.dumps(claim), "waiting"),
        )
    for policy in read_data("policies.json"):
        save_record(connection, "policy", policy["policy_id"], policy)
    for customer in read_data("customers.json"):
        save_record(connection, "customer", customer["customer_id"], customer)
    for handler in read_data("handlers.json"):
        save_record(connection, "handler", handler["handler_id"], handler)
    save_record(connection, "plans", "plans", read_data("plans.json"))
    save_record(connection, "company", "company", read_data("company.json"))
    save_record(connection, "text", "policy_wording", read_data("policy_wording.md"))
    save_record(connection, "text", "claims_manual", read_data("claims_manual.md"))
    connection.commit()


def seed_if_empty(connection: sqlite3.Connection) -> None:
    """Seed the database when it has no claims yet."""
    if connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 0:
        seed(connection)


if __name__ == "__main__":
    with connect() as db:
        seed(db)
    print("Seeded the database from data/")
