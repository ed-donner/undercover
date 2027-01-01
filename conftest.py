import pytest


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    """Give every test its own database, seeded from data/ on first use."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
