"""Rebuild the database from data/ with every claim waiting: uv run -m backend.seed"""

import json
from contextlib import closing
from pathlib import Path
from typing import Any

from backend import db

DATA = Path(__file__).parent.parent / "data"


def load(name: str) -> Any:
    """Read one JSON file from data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed() -> dict[str, int]:
    """Rebuild the database from data/ and count the records of each kind."""
    claims = load("claims.json")
    policies = load("policies.json")
    customers = load("customers.json")
    handlers = load("handlers.json")
    with closing(db.connect()) as connection, connection:
        connection.executescript(db.SCHEMA)
        connection.executemany(
            """INSERT INTO claims (claim_id, position, policy_id, customer_id,
            claim_type, submitted_on, incident_date, incident_location, summary,
            story, items, amount_claimed, documents, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'waiting')""",
            [
                (
                    c["claim_id"],
                    position,
                    c["policy_id"],
                    c["customer_id"],
                    c["claim_type"],
                    c["submitted_on"],
                    c["incident_date"],
                    c["incident_location"],
                    c["summary"],
                    c["story"],
                    json.dumps(c["items"]),
                    c["amount_claimed"],
                    json.dumps(c["documents"]),
                )
                for position, c in enumerate(claims)
            ],
        )
        connection.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(p["policy_id"], json.dumps(p)) for p in policies],
        )
        connection.executemany(
            "INSERT INTO customers VALUES (?, ?)",
            [(c["customer_id"], json.dumps(c)) for c in customers],
        )
        connection.executemany(
            "INSERT INTO handlers VALUES (?, ?)",
            [(h["handler_id"], json.dumps(h)) for h in handlers],
        )
    return {
        "claims": len(claims),
        "policies": len(policies),
        "customers": len(customers),
        "handlers": len(handlers),
    }


def main() -> None:
    """Seed the database and say what it holds."""
    counts = seed()
    print(f"Seeded {db.path()}: " + ", ".join(f"{n} {k}" for k, n in counts.items()))


if __name__ == "__main__":
    main()
