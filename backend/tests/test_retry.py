"""Atomic retry reservation, attempt ownership and payment isolation."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.tests.test_failure import fail
from backend.tests.test_workflow import CLAIM, decision, prepare


def failed_claim(client):
    client.post(f"{CLAIM}/start", json={"thread_id": "old"})
    assert fail(client, "old").status_code == 200


def reserve(client, old="old", new="new"):
    return client.post(
        f"{CLAIM}/retry",
        json={
            "failed_thread_id": old,
            "thread_id": new,
        },
    )


def test_retry_preserves_evidence_and_attempt_history(client):
    failed_claim(client)
    before = client.get(CLAIM).json()
    history = client.get(f"{CLAIM}/activity").json()
    response = reserve(client)
    assert response.status_code == 200
    after = response.json()
    assert after["thread_id"] == "new"
    assert after["state"] == "in_progress"
    assert after["run_failed"] is False
    assert after["source"] == before["source"]
    assert after["decision"] is None
    events = client.get(f"{CLAIM}/activity").json()
    assert events[: len(history)] == history
    assert [event["kind"] for event in events[-2:]] == [
        "retry_requested",
        "run_started",
    ]
    assert "old" in events[-2]["summary"]
    assert str(history[-1]["id"]) in events[-2]["summary"]
    assert {event["thread_id"] for event in events} == {"old", "new"}
    assert reserve(client).status_code == 409


@pytest.mark.parametrize("state", ["waiting", "healthy", "historical", "unbacked"])
def test_only_current_recorded_failure_is_eligible(client, state):
    if state != "waiting":
        client.post(f"{CLAIM}/start", json={"thread_id": "old"})
    store = client.app.state.store
    with store.connect() as db:
        if state == "historical":
            store.event(db, "CLM-1001", "earlier", "run_failure", "Earlier failure")
        if state == "unbacked":
            db.execute("UPDATE claims SET run_failed=1 WHERE id='CLM-1001'")
    before = client.get(CLAIM).json()
    events = client.get(f"{CLAIM}/activity").json()
    assert reserve(client).status_code == 409
    assert client.get(CLAIM).json() == before
    assert client.get(f"{CLAIM}/activity").json() == events


@pytest.mark.parametrize("outcome", ["approve", "signed", "paid", "decline", "refer"])
def test_retry_cannot_replace_any_recorded_outcome(client, outcome):
    approval = outcome in {"approve", "signed", "paid"}
    prepare(client, "1000.01" if approval else "0", "approve" if approval else outcome)
    if outcome in {"signed", "paid"}:
        client.post(f"{CLAIM}/sign-off", json={"handler_id": "HND-01"})
    if outcome == "paid":
        client.post(
            f"{CLAIM}/payment",
            json={
                "amount": "1000.01",
                "decision_thread_id": "t",
            },
        )
    assert fail(client).status_code == 200
    before = client.get(CLAIM).json()
    history = client.get(f"{CLAIM}/activity").json()
    assert reserve(client, old="t").status_code == 409
    assert client.get(CLAIM).json() == before
    assert client.get(f"{CLAIM}/activity").json() == history


def test_replacement_must_be_fresh_and_observe_current_thread(client):
    failed_claim(client)
    assert reserve(client, new="old").status_code == 409
    assert reserve(client, old="not-current").status_code == 409
    assert reserve(client).status_code == 200
    assert fail(client, "new").status_code == 200
    assert reserve(client).status_code == 409
    assert reserve(client, old="new", new="old").status_code == 409
    assert reserve(client, old="new", new="fresh").status_code == 200


def test_retry_api_requires_valid_fields_and_known_claim(client):
    assert client.post(f"{CLAIM}/retry", json={}).status_code == 422
    assert (
        client.post(
            f"{CLAIM}/retry",
            json={
                "thread_id": "",
                "failed_thread_id": "old",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/claims/missing/retry",
            json={
                "thread_id": "new",
                "failed_thread_id": "old",
            },
        ).status_code
        == 404
    )
    assert client.post(f"{CLAIM}/payment", json={"amount": "1"}).status_code == 422


def test_concurrent_retries_have_one_winner(client):
    failed_claim(client)

    def retry(number):
        return reserve(client, new=f"new-{number}").status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(retry, range(2)))
    assert sorted(results) == [200, 409]
    events = client.get(f"{CLAIM}/activity").json()
    assert len([event for event in events if event["kind"] == "retry_requested"]) == 1
    assert client.get(CLAIM).json()["thread_id"] in {"new-0", "new-1"}


def test_retired_attempt_cannot_write_or_pay_replacement(client):
    failed_claim(client)
    reserve(client)
    before = client.get(CLAIM).json()
    assert fail(client, "old").status_code == 409
    assert (
        client.post(
            f"{CLAIM}/activity",
            json={
                "thread_id": "old",
                "kind": "tool_result",
                "summary": "Late result",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(f"{CLAIM}/decision", json=decision("10", thread="old")).status_code
        == 409
    )
    assert client.get(CLAIM).json() == before
    assert (
        client.post(f"{CLAIM}/decision", json=decision("10", thread="new")).status_code
        == 200
    )
    events = client.get(f"{CLAIM}/activity").json()
    assert (
        client.post(
            f"{CLAIM}/payment",
            json={
                "amount": "10",
                "decision_thread_id": "old",
            },
        ).status_code
        == 409
    )
    assert client.get(f"{CLAIM}/activity").json() == events
    assert client.get(CLAIM).json()["payment"] is None
    assert (
        client.post(
            f"{CLAIM}/payment",
            json={
                "amount": "10",
                "decision_thread_id": "new",
            },
        ).status_code
        == 200
    )
