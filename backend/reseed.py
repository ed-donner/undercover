"""Delete the database and seed it again from data/: `uv run -m backend.reseed`."""

from backend import db


def main() -> None:
    """Rebuild the database named by UNDERCOVER_DB."""
    db.path().unlink(missing_ok=True)
    db.connect().close()
    print(f"Reseeded {db.path()}")


if __name__ == "__main__":
    main()
