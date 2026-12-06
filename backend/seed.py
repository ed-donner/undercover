"""Rebuild the database from data/: uv run -m backend.seed"""

from backend import db

counts = db.seed()
print(
    f"Seeded {counts['claims']} claims, {counts['policies']} policies, "
    f"{counts['customers']} customers and {counts['handlers']} handlers "
    f"into {db.db_path()}"
)
