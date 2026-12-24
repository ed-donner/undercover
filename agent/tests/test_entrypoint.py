"""Tests for the AgentCore app boundary and background work lifecycle."""

import os
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from agent import entrypoint


@pytest.fixture(autouse=True)
def local_agent(monkeypatch):
    entrypoint.INITIALIZATION.update(ready=False)
    entrypoint.claim_agent.ACTIVE_CLAIMS.clear()
    monkeypatch.setenv("UNDERCOVER_API_KEY", "local-test-key")
    monkeypatch.delenv("UNDERCOVER_AGENT_RUNTIME", raising=False)
    monkeypatch.setattr(entrypoint, "is_runtime", lambda: False)
    monkeypatch.setattr(entrypoint, "open_checkpoints", lambda: None)
    yield
    entrypoint.claim_agent.ACTIVE_CLAIMS.clear()


def post(client, payload, *, key: str | None = "local-test-key"):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return client.post("/invocations", json=payload, headers=headers)


def test_import_leaves_identity_and_checkpoint_resources_uninitialized():
    assert entrypoint.INITIALIZATION["ready"] is False
    assert entrypoint.claim_agent.CHECKPOINTERS.pool is None
    assert entrypoint.improver.CHECKPOINTER.pool is None


def test_runtime_identity_credentials_are_fetched_from_configured_providers(
    monkeypatch,
):
    requested = []

    class Identity:
        def __init__(self, region):
            requested.append({"region": region})

        async def get_api_key(self, *, provider_name, agent_identity_token):
            requested.append({"provider": provider_name, "token": agent_identity_token})
            return f"secret-for-{provider_name}"

    providers = {
        "OPENROUTER_API_KEY": "openrouter-provider",
        "UNDERCOVER_API_KEY": "undercover-provider",
        "DATABASE_URL": "database-provider",
    }
    original = {name: os.environ.get(name) for name in providers}
    try:
        for name, provider in providers.items():
            if original[name] is not None:
                monkeypatch.setenv(name, original[name] or "")
            else:
                monkeypatch.delenv(name, raising=False)
            monkeypatch.setenv(f"AGENTCORE_CREDENTIAL_{name}_NAME", provider)

        entrypoint.load_runtime_credentials(Identity, "workload-token")

        assert requested[0] == {"region": "us-west-2"}
        assert requested[1:] == [
            {"provider": provider, "token": "workload-token"}
            for provider in providers.values()
        ]
        for name, provider in providers.items():
            assert os.environ[name] == f"secret-for-{provider}"
    finally:
        for name, value in original.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    assert {name: os.environ.get(name) for name in providers} == original


def test_first_health_request_initializes_credentials_and_resources_once(monkeypatch):
    calls = []

    def credentials():
        calls.append("identity")
        monkeypatch.setenv("UNDERCOVER_API_KEY", "runtime-key")

    monkeypatch.setattr(entrypoint, "is_runtime", lambda: True)
    monkeypatch.setattr(entrypoint, "load_runtime_credentials", credentials)
    monkeypatch.setattr(entrypoint, "open_checkpoints", lambda: calls.append("pool"))
    entrypoint.INITIALIZATION.update(ready=False)
    client = TestClient(entrypoint.app)

    assert post(client, {"operation": "health"}, key=None).json() == {"healthy": True}
    assert post(client, {"operation": "health"}, key=None).json() == {"healthy": True}
    assert calls == ["identity", "pool"]


def test_failed_initialization_retries_on_the_next_request(monkeypatch):
    attempts = []

    def credentials():
        attempts.append("identity")
        if len(attempts) == 1:
            raise RuntimeError("Identity is temporarily unavailable")
        monkeypatch.setenv("UNDERCOVER_API_KEY", "runtime-key")

    monkeypatch.setattr(entrypoint, "is_runtime", lambda: True)
    monkeypatch.setattr(entrypoint, "load_runtime_credentials", credentials)
    monkeypatch.setattr(entrypoint, "open_checkpoints", lambda: attempts.append("pool"))
    entrypoint.INITIALIZATION.update(ready=False)
    client = TestClient(entrypoint.app, raise_server_exceptions=False)

    assert post(client, {"operation": "health"}, key=None).status_code == 500
    assert entrypoint.INITIALIZATION["ready"] is False
    assert post(client, {"operation": "health"}, key=None).json() == {"healthy": True}
    assert attempts == ["identity", "identity", "pool"]


def test_local_calls_need_bearer_key_except_for_health(monkeypatch):
    client = TestClient(entrypoint.app)
    assert post(client, {"operation": "health"}, key=None).json() == {"healthy": True}
    assert (
        post(client, {"operation": "work_run", "run_id": "r1"}, key=None).status_code
        == 401
    )

    called = []
    monkeypatch.setattr(
        entrypoint,
        "work_run",
        lambda request: called.append(request.run_id) or {"accepted": True},
    )
    monkeypatch.setattr(entrypoint, "is_runtime", lambda: True)
    response = post(client, {"operation": "work_run", "run_id": "r1"}, key=None)
    assert response.json() == {"accepted": True}
    assert called == ["r1"]


def test_unknown_and_malformed_operations_return_400():
    client = TestClient(entrypoint.app)
    unknown = post(client, {"operation": "run_the_world"})
    malformed = post(client, {"operation": "work_run"})
    extra = post(client, {"operation": "resume_claim", "claim_id": "C1", "extra": 1})
    assert unknown.status_code == 400
    assert "Unknown agent operation" in unknown.text
    assert malformed.status_code == 400
    assert extra.status_code == 400


def test_work_run_acceptance_and_status_refusal(monkeypatch):
    scheduled = []
    dispatches = []
    run = {
        "status": "in_progress",
        "run_type": "dispatch",
        "concurrency": 3,
        "items": [],
    }
    monkeypatch.setattr(entrypoint, "_read_run", lambda _run_id: run)
    monkeypatch.setattr(
        entrypoint.dispatcher,
        "dispatch",
        lambda *args, **kwargs: dispatches.append((args, kwargs)),
    )
    monkeypatch.setattr(entrypoint, "_with_heartbeat", lambda _kind, _id, work: work())
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work: scheduled.append((name, work)),
    )

    accepted = entrypoint.work_run(entrypoint.RunRequest(run_id="run-1"))
    assert accepted == {"accepted": True, "run_id": "run-1"}
    assert scheduled[0][0] == "run:run-1"
    scheduled[0][1]()
    assert dispatches == [(("run-1", 3, None), {"evaluation": False})]

    run["status"] = "stopped"
    assert entrypoint.work_run(entrypoint.RunRequest(run_id="run-1")) == {
        "refused": "Run is not running"
    }


def test_work_run_evaluation_passes_only_created_claim_ids(monkeypatch):
    scheduled = []
    dispatches = []
    monkeypatch.setattr(
        entrypoint,
        "_read_run",
        lambda _run_id: {
            "status": "in_progress",
            "run_type": "evaluation",
            "concurrency": 5,
            "items": [{"claim_id": "copy-1"}],
        },
    )
    monkeypatch.setattr(
        entrypoint.dispatcher,
        "dispatch",
        lambda *args, **kwargs: dispatches.append((args, kwargs)),
    )
    monkeypatch.setattr(entrypoint, "_with_heartbeat", lambda _kind, _id, work: work())
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work: scheduled.append((name, work)),
    )

    assert entrypoint.work_run(entrypoint.RunRequest(run_id="eval-1")) == {
        "accepted": True,
        "run_id": "eval-1",
    }
    scheduled[0][1]()
    assert dispatches == [(("eval-1", 5, ["copy-1"]), {"evaluation": True})]


def test_round_work_reads_app_state_and_carries_reviewed_proposal(monkeypatch):
    scheduled = []
    actions = []
    record = {"status": "starting", "stop_requested": False}

    class Round:
        def __init__(self, _round_id):
            pass

        def get_round_for_work(self):
            return record

    monkeypatch.setattr(entrypoint, "ImproverBackend", Round)
    monkeypatch.setattr(entrypoint, "_with_heartbeat", lambda _kind, _id, work: work())
    monkeypatch.setattr(
        entrypoint.improver, "run_round", lambda rid: actions.append((rid, None))
    )
    monkeypatch.setattr(
        entrypoint.improver,
        "resume_round",
        lambda rid, decision, reason: actions.append((rid, decision, reason)),
    )
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work: scheduled.append((name, work)),
    )

    assert entrypoint.work_round(entrypoint.RoundRequest(round_id="round-1")) == {
        "accepted": True,
        "round_id": "round-1",
    }
    scheduled.pop()[1]()
    assert actions == [("round-1", None)]

    record.clear()
    record.update(
        status="working",
        stop_requested=False,
        proposal_review={
            "proposal_id": "proposal-1",
            "decision": "reject",
            "reason": "Try a narrower rule.",
        },
    )
    result = entrypoint.carry_round_on(
        entrypoint.CarryRoundRequest(round_id="round-1", proposal_id="proposal-1")
    )
    assert result == {"accepted": True, "round_id": "round-1"}
    scheduled.pop()[1]()
    assert actions[-1] == ("round-1", "reject", "Try a narrower rule.")

    record["status"] = "awaiting_approval"
    assert entrypoint.carry_round_on(
        entrypoint.CarryRoundRequest(round_id="round-1", proposal_id="proposal-1")
    ) == {"refused": "The proposal review is no longer open"}


@pytest.mark.parametrize(
    ("kind", "work_id", "endpoint"),
    [
        ("run", "run-1", "/api/runs/run-1/heartbeat"),
        ("round", "round-1", "/api/improvements/round-1/heartbeat"),
        ("claim", "CLM-1001", "/api/claims/CLM-1001/heartbeat"),
    ],
)
def test_each_background_work_type_refreshes_its_own_heartbeat(
    monkeypatch, kind, work_id, endpoint
):
    requests = []

    class Event:
        def __init__(self):
            self.waits = 0

        def wait(self, _seconds):
            self.waits += 1
            return self.waits > 1

        def set(self):
            return None

    class Thread:
        def __init__(self, *, target, daemon):
            self.target = target
            assert daemon is True

        def start(self):
            self.target()

        def join(self, timeout=None):
            assert timeout == 1

    class Backend:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, path):
            requests.append(path)
            return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr(entrypoint.threading, "Event", Event)
    monkeypatch.setattr(entrypoint.threading, "Thread", Thread)
    monkeypatch.setattr(
        entrypoint, "backend_client", lambda *_args, **_kwargs: Backend()
    )
    entrypoint._with_heartbeat(kind, work_id, lambda: None)
    assert requests == [endpoint]


def test_run_failure_stops_only_the_named_run(monkeypatch):
    requests = []
    scheduled = []

    class Backend:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, path, json=None):
            requests.append((path, json))
            return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr(
        entrypoint,
        "_read_run",
        lambda _run_id: {
            "status": "in_progress",
            "run_type": "dispatch",
            "concurrency": 1,
            "items": [],
        },
    )
    monkeypatch.setattr(
        entrypoint, "backend_client", lambda *_args, **_kwargs: Backend()
    )
    monkeypatch.setattr(
        entrypoint.dispatcher,
        "dispatch",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("dispatch failed")
        ),
    )
    monkeypatch.setattr(
        entrypoint,
        "_with_heartbeat",
        lambda _kind, _id, work: work(),
    )
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work: scheduled.append((name, work)),
    )

    assert entrypoint.work_run(entrypoint.RunRequest(run_id="run-1"))["accepted"]
    with pytest.raises(RuntimeError, match="dispatch failed"):
        scheduled[0][1]()
    assert requests == [
        (
            "/api/runs/run-1/stop",
            {"reason": "The agent failed: RuntimeError"},
        )
    ]


def test_resume_claim_reserves_and_releases_backend_lease(monkeypatch):
    claim = {
        "thread_id": "thread-1",
        "configuration": {"version": 1},
        "status": "decided",
        "paid_amount": 1200,
    }
    scheduled = []
    requests = []

    class Backend:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, path):
            requests.append(path)
            return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr(entrypoint, "_claim_details", lambda _claim_id: claim)
    monkeypatch.setattr(entrypoint.claim_agent, "claim_is_paused", lambda *_args: True)
    monkeypatch.setattr(
        entrypoint, "backend_client", lambda *_args, **_kwargs: Backend()
    )
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work: scheduled.append((name, work)),
    )

    accepted = entrypoint.resume_claim(entrypoint.ClaimRequest(claim_id="CLM-1001"))
    assert accepted == {"accepted": True}
    assert requests == ["/api/claims/CLM-1001/resume-start"]
    assert scheduled[0][0] == "resume:CLM-1001"
    monkeypatch.setattr(entrypoint, "_with_heartbeat", lambda _kind, _id, work: work())
    monkeypatch.setattr(entrypoint, "_work_claim", lambda *_args, **_kwargs: None)
    scheduled[0][1]()
    assert requests[-1] == "/api/claims/CLM-1001/resume-stop"

    monkeypatch.setattr(entrypoint.claim_agent, "claim_is_paused", lambda *_args: False)
    refused = entrypoint.resume_claim(entrypoint.ClaimRequest(claim_id="CLM-1001"))
    assert refused == {"refused": "Claim is not paused for a handler response"}


@pytest.mark.parametrize("fail", [False, True])
def test_ping_stays_busy_until_background_work_succeeds_or_fails(fail):
    started = threading.Event()
    release = threading.Event()

    def work():
        started.set()
        assert release.wait(3)
        if fail:
            raise RuntimeError("stub work failure")

    entrypoint._start_task("test-work", work)
    assert started.wait(2)
    client = TestClient(entrypoint.app)
    assert client.get("/ping").json()["status"] == "HealthyBusy"
    release.set()

    deadline = time.monotonic() + 2
    while (
        entrypoint.app.get_async_task_info()["active_count"]
        and time.monotonic() < deadline
    ):
        time.sleep(0.01)
    assert client.get("/ping").json()["status"] == "Healthy"
