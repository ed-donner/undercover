from pathlib import Path

import pytest

from backend.seed import ensure_database


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every test at a fresh, seeded temporary SQLite database."""
    db_file = tmp_path / "undercover.db"
    monkeypatch.setenv("UNDERCOVER_DB", str(db_file))
    ensure_database()
    return db_file
