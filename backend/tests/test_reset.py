"""The local reset command preserves evidence and creates a recoverable backup."""

import sqlite3
from pathlib import Path

import pytest

from backend import reset_claims as reset
from backend.main import create_app
from backend.store import Store
from backend.tests.test_failure import fail
from backend.tests.test_workflow import CLAIM, prepare


def processing_snapshot(store):
    with store.connect() as db:
        queries = {
            "claims": "SELECT * FROM claims",
            "activity": "SELECT * FROM activity",
            "records": "SELECT * FROM records",
        }
        return {
            name: [tuple(row) for row in db.execute(query)]
            for name, query in queries.items()
        }


def populate(client):
    prepare(client, "1000.01")
    client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"})
    client.post(
        f"{CLAIM}/payment",
        json={
            "amount": "1000.01",
            "decision_thread_id": "t",
        },
    )
    client.post("/api/claims/CLM-1002/start", json={"thread_id": "failed"})
    client.post(
        "/api/claims/CLM-1002/activity",
        json={
            "thread_id": "failed",
            "kind": "run_failure",
            "summary": "Test failure",
        },
    )
    client.post("/api/claims/CLM-1003/start", json={"thread_id": "active"})
    assert fail(client).status_code == 200
    return client.app.state.store


def test_reset_backs_up_results_and_preserves_every_business_record(client):
    store = populate(client)
    before = processing_snapshot(store)
    result = reset.reset_claims(Path(store.path), dry_run=False)
    assert result.claims == 25
    assert result.decisions == 1
    assert result.sign_offs == 1
    assert result.payments == 1
    assert result.activity > 0
    assert result.backup is not None
    assert processing_snapshot(Store(result.backup)) == before
    after = processing_snapshot(store)
    assert after["records"] == before["records"]
    assert after["activity"] == []
    for claim in store.claims():
        assert claim.state == "waiting"
        assert claim.thread_id is None
        assert claim.run_failed is False
        assert claim.decision is None
        assert claim.sign_off is None
        assert claim.payment is None
    with store.connect() as db:
        assert (
            db.execute(
                "SELECT COUNT(*) FROM claims WHERE payout_cents IS NOT NULL"
            ).fetchone()[0]
            == 0
        )
    reopened = Store(store.path)
    reopened.initialize()
    assert all(claim.state == "waiting" for claim in reopened.claims())


def test_dry_run_changes_nothing_and_makes_no_backup(client, capsys):
    store = populate(client)
    before = processing_snapshot(store)
    assert reset.main(["--database", store.path, "--dry-run"]) == 0
    assert "Dry run: 25 claims would be reset to waiting" in capsys.readouterr().out
    assert processing_snapshot(store) == before
    assert list(Path(store.path).parent.glob("*-before-reset-*")) == []


def test_command_uses_environment_path_and_can_reset_twice(client, monkeypatch, capsys):
    store = populate(client)
    monkeypatch.setenv("DATABASE_PATH", store.path)
    assert reset.main([]) == 0
    assert "Reset 25 claims to waiting" in capsys.readouterr().out
    assert reset.main([]) == 0
    assert len(list(Path(store.path).parent.glob("*-before-reset-*"))) == 2
    assert store.activity("CLM-1001") == []


def test_failed_update_rolls_back_activity_and_preserves_backup(client):
    store = populate(client)
    before = processing_snapshot(store)
    with store.connect() as db:
        db.execute("""CREATE TRIGGER reject_reset BEFORE UPDATE ON claims
                      BEGIN SELECT RAISE(ABORT, 'Test reset failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="Test reset failure"):
        reset.reset_claims(Path(store.path), dry_run=False)
    assert processing_snapshot(store) == before
    backups = list(Path(store.path).parent.glob("*-before-reset-*"))
    assert len(backups) == 1
    assert processing_snapshot(Store(backups[0])) == before


def test_missing_or_unrelated_database_is_not_created_or_modified(tmp_path, capsys):
    missing = tmp_path / "missing.sqlite3"
    assert reset.main(["--database", str(missing)]) == 1
    assert not missing.exists()
    assert "Reset failed" in capsys.readouterr().err
    other = tmp_path / "other.sqlite3"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE unrelated (value TEXT)")
        db.execute("INSERT INTO unrelated VALUES ('keep')")
    assert reset.main(["--database", str(other)]) == 1
    with sqlite3.connect(other) as db:
        assert db.execute("SELECT value FROM unrelated").fetchall() == [("keep",)]
    assert list(tmp_path.glob("*-before-reset-*")) == []


def test_no_reset_route_is_exposed(tmp_path):
    paths = create_app(tmp_path / "not-started.sqlite3").openapi()["paths"]
    assert all("reset" not in path for path in paths)
