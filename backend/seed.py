"""Reset the database to the seed data: uv run -m backend.seed"""

from backend.db import db_path, seed


def main() -> None:
    """Seed the database and say what was loaded."""
    counts = seed()
    loaded = ", ".join(f"{count} {name}" for name, count in counts.items())
    print(f"Seeded {db_path()}: {loaded}")


if __name__ == "__main__":
    main()
