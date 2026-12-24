"""Terminal failure is stored for the current attempt, with legacy migration."""

import pytest

from backend.store import Store
from backend.tests.test_workflow import CLAIM, decision, prepare


def fail(client, thread="t"):
    return client.post(
        f"{CLAIM}/activity",
        json={
            "thread_id": thread,
            "kind": "run_failure",
            "summary": "Model unavailable",
        },
    )


def test_failure_is_terminal_and_owned(client):
    client.post(f"{CLAIM}/start", json={"thread_id": "t"})
    assert client.get(CLAIM).json()["run_failed"] is False
    assert fail(client, "other").status_code == 409
    assert client.get(CLAIM).json()["run_failed"] is False
    assert fail(client).status_code == 200
    before = client.get(CLAIM).json()
    history = client.get(f"{CLAIM}/activity").json()
    assert before["run_failed"] is True
    assert before["state"] == "in_progress"
    assert fail(client).status_code == 409
    assert client.post(f"{CLAIM}/decision", json=decision()).status_code == 409
    for kind in ("tool_action", "tool_result"):
        assert (
            client.post(
                f"{CLAIM}/activity",
                json={
                    "thread_id": "t",
                    "kind": kind,
                    "summary": "Late event",
                },
            ).status_code
            == 409
        )
    assert client.get(CLAIM).json() == before
    assert client.get(f"{CLAIM}/activity").json() == history
    reopened = Store(client.app.state.store.path)
    reopened.initialize()
    assert reopened.claim("CLM-1001").run_failed is True


def test_failed_failure_event_rolls_back_flag(client, monkeypatch):
    client.post(f"{CLAIM}/start", json={"thread_id": "t"})

    def unavailable(*args):
        raise RuntimeError("write failed")

    monkeypatch.setattr(Store, "event", unavailable)
    with pytest.raises(RuntimeError, match="write failed"):
        fail(client)
    assert client.get(CLAIM).json()["run_failed"] is False
    assert len(client.get(f"{CLAIM}/activity").json()) == 1


@pytest.mark.parametrize("paid", [False, True])
def test_failure_preserves_recorded_decision_and_payment(client, paid):
    prepare(client, "1000.00")
    if paid:
        client.post(
            f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": "1000.00"}
        )
    before = client.get(CLAIM).json()
    assert fail(client).status_code == 200
    after = client.get(CLAIM).json()
    for key in ("decision", "state", "sign_off", "payment"):
        assert after[key] == before[key]
    if not paid:
        assert (
            client.post(
                f"{CLAIM}/payment",
                json={"decision_thread_id": "t", "amount": "1000.00"},
            ).status_code
            == 200
        )


def test_legacy_migration_backfills_only_current_thread(client):
    prepare(client, "1000.01")
    client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"})
    client.post(
        f"{CLAIM}/payment", json={"decision_thread_id": "t", "amount": "1000.01"}
    )
    fail(client)
    store = client.app.state.store
    with store.connect() as db:
        db.execute(
            "UPDATE claims SET state='in_progress', thread_id='current' "
            "WHERE id='CLM-1002'"
        )
        store.event(db, "CLM-1002", "earlier", "run_failure", "Old failure")
        db.execute("ALTER TABLE claims DROP COLUMN run_failed")
    before = store.activity("CLM-1001")
    for _ in range(2):
        store.initialize()
        decided = store.claim("CLM-1001")
        assert decided.run_failed is True
        assert decided.decision is not None
        assert decided.sign_off is not None
        assert decided.payment is not None
        assert store.activity("CLM-1001") == before
        assert store.claim("CLM-1002").run_failed is False
        assert len(store.claims()) == 25
        assert store.claim("CLM-1003").run_failed is False
