"""Rebuild the database from UnderCover's records in data/."""

import json
from pathlib import Path
from typing import Any

from backend import db

DATA = Path(__file__).parent.parent / "data"


def read(name: str) -> Any:
    """Return the parsed JSON file of that name in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed() -> str:
    """Rebuild the database with every claim waiting, and say what it holds."""
    claims = read("claims.json")
    policies = read("policies.json")
    customers = read("customers.json")
    handlers = read("handlers.json")
    with db.connect() as connection:
        connection.executescript(db.SCHEMA)
        connection.executemany(
            "INSERT INTO claims (claim_id, position, customer_id, record, status)"
            " VALUES (?, ?, ?, ?, 'waiting')",
            [
                (claim["claim_id"], position, claim["customer_id"], json.dumps(claim))
                for position, claim in enumerate(claims)
            ],
        )
        connection.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(policy["policy_id"], json.dumps(policy)) for policy in policies],
        )
        connection.executemany(
            "INSERT INTO customers VALUES (?, ?)",
            [(customer["customer_id"], json.dumps(customer)) for customer in customers],
        )
        connection.executemany(
            "INSERT INTO handlers VALUES (?, ?)",
            [(handler["handler_id"], json.dumps(handler)) for handler in handlers],
        )
    return (
        f"Seeded {len(claims)} claims, {len(policies)} policies, "
        f"{len(customers)} customers and {len(handlers)} handlers into {db.path()}"
    )


if __name__ == "__main__":
    print(seed())
