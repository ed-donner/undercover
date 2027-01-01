"""Rebuild the database from data/: uv run -m backend.seed"""

from backend import db

if __name__ == "__main__":
    print(f"Seeded {db.seed(db.path())} claims into {db.path()}")
