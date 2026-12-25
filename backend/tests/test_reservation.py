"""CLI/API reservations and dispatch reservations use one transaction."""

from concurrent.futures import ThreadPoolExecutor

from backend.models import Start
from backend.tests.test_workflow import CLAIM
from backend.workflow import ConflictError, Workflow


def test_api_and_dispatch_reservation_have_exactly_one_owner(client):
    store = client.app.state.store

    def reserve(source):
        if source == "cli":
            return client.post(f"{CLAIM}/start", json={"thread_id": source}).status_code
        try:
            Workflow(store).start("CLM-1001", Start(thread_id=source))
        except ConflictError:
            return 409
        return 200

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve, ["cli", "dashboard"]))
    assert sorted(results) == [200, 409]
    claim = client.get(CLAIM).json()
    events = client.get(f"{CLAIM}/activity").json()
    assert claim["state"] == "in_progress"
    assert claim["thread_id"] in {"cli", "dashboard"}
    assert len(events) == 1
    assert events[0]["kind"] == "run_started"
    assert events[0]["thread_id"] == claim["thread_id"]
    assert claim["decision"] is None
    assert claim["payment"] is None
