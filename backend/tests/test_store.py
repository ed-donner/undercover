"""Persistence checks independent of model services and evaluation records."""

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.store import DATA, SEED_FILES, Store, cents, dollars


@pytest.fixture
def store(tmp_path):
    result = Store(tmp_path / "claims.sqlite3")
    result.initialize()
    return result


def test_seed_is_complete_and_allowlisted(tmp_path, monkeypatch):
    opened = []
    read_text = Path.read_text

    def read(path, *args, **kwargs):
        opened.append(path.name)
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    store = Store(tmp_path / "seed.sqlite3")
    store.initialize()
    assert opened == list(SEED_FILES)
    claims = store.claims()
    assert [claim.claim_id for claim in claims] == [
        f"CLM-{number}" for number in range(1001, 1026)
    ]
    assert all(claim.state == "waiting" for claim in claims)
    plans = store.get_record("plans", "current")["plans"]
    assert isinstance(plans, list)
    assert len(plans) == 3
    assert len(store.records("handlers")) == 3
    for claim in claims:
        policy = store.get_record("policies", str(claim.source["policy_id"]))
        assert policy["customer_id"] == claim.source["customer_id"]
        assert claim.source["items"]
        assert claim.source["documents"]
        assert claim.source["story"]
        customer = store.get_record("customers", str(claim.source["customer_id"]))
        assert customer["name"] == claim.customer_name
    assert (
        store.get_record("wording", "current")["text"]
        == (DATA / "policy_wording.md").read_text()
    )
    settings = store.get_record("settings", "current")
    assert settings == {"currency": "USD", "payout_approval_limit_cents": 100000}
    instructions = str(store.get_record("instructions", "current")["text"])
    for term in (
        "customer",
        "history",
        "deductible once",
        "add-ons",
        "two- or three-sentence",
        "policy sections",
    ):
        assert term in instructions


def test_reinitialization_and_reopening_preserve_mutable_data(store):
    with store.connect() as db:
        db.execute("""UPDATE claims SET state='in_progress', thread_id='t',
                   decision='{}', payment='{}' WHERE id='CLM-1001'""")
        store.event(db, "CLM-1001", "t", "tool_action", "Read claim")
    reopened = Store(store.path)
    reopened.initialize()
    with reopened.connect() as db:
        row = db.execute("SELECT * FROM claims WHERE id='CLM-1001'").fetchone()
        assert row["state"] == "in_progress"
        assert row["decision"] == "{}"
        assert row["payment"] == "{}"
        assert db.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 25
    assert reopened.activity("CLM-1001")[0].summary == "Read claim"
    with pytest.raises(LookupError):
        reopened.get_record("claims", "missing")


@pytest.mark.parametrize("value", ["0", "999.99", "1000", "1000.01"])
def test_money_roundtrip(value):
    assert Decimal(dollars(cents(value))) == Decimal(value)


@pytest.mark.parametrize("value", ["-0.01", "NaN", "Infinity", "1.001"])
def test_invalid_money(value):
    with pytest.raises(ValidationError):
        cents(value)
