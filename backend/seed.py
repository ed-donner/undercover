"""Reset the database from the records in data/."""

import json
from pathlib import Path

from backend import db

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SOURCE_FILES = [
    "company.json",
    "plans.json",
    "policies.json",
    "customers.json",
    "handlers.json",
    "claims.json",
    "policy_wording.md",
]


def read(name: str) -> str:
    """Read one of the seed files."""
    return (DATA_DIR / name).read_text(encoding="utf-8")


def seed() -> dict[str, int]:
    """Reset the database from data/ and return how many records it loaded."""
    policies = json.loads(read("policies.json"))
    customers = json.loads(read("customers.json"))
    handlers = json.loads(read("handlers.json"))
    claims = json.loads(read("claims.json"))
    with db.connect() as connection:
        db.reset(connection)
        connection.executemany(
            "INSERT INTO documents (name, content) VALUES (?, ?)",
            [
                (name, read(name))
                for name in SOURCE_FILES
                if name not in {"policies.json", "customers.json", "claims.json"}
            ],
        )
        connection.executemany(
            "INSERT INTO policies (policy_id, data) VALUES (?, ?)",
            [(policy["policy_id"], json.dumps(policy)) for policy in policies],
        )
        connection.executemany(
            "INSERT INTO customers (customer_id, data) VALUES (?, ?)",
            [(customer["customer_id"], json.dumps(customer)) for customer in customers],
        )
        connection.executemany(
            "INSERT INTO claims (claim_id, position, status, data) "
            "VALUES (?, ?, 'waiting', ?)",
            [
                (claim["claim_id"], position, json.dumps(claim))
                for position, claim in enumerate(claims, start=1)
            ],
        )
    return {
        "claims": len(claims),
        "policies": len(policies),
        "customers": len(customers),
        "handlers": len(handlers),
    }


def main() -> None:
    """Reset the database and say what was loaded."""
    counts = seed()
    print(
        f"Loaded {counts['claims']} claims, {counts['policies']} policies, "
        f"{counts['customers']} customers and {counts['handlers']} handlers "
        f"into {db.path()}"
    )


if __name__ == "__main__":
    main()
