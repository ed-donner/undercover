"""Reset the database to the seed data: uv run -m backend.seed"""

from backend.db import connect, db_path, reset


def main() -> None:
    """Reset the database and say where it is."""
    with connect() as db:
        reset(db)
    print(f"Seeded {db_path()}")


if __name__ == "__main__":
    main()
