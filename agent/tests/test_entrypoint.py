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
    entrypoint.RUN_ACTIVE.update(value=False)
    entrypoint.RUN_KIND.update(value="")
    entrypoint.INITIALIZATION.update(ready=False)
    entrypoint.claim_agent.ACTIVE_CLAIMS.clear()
    monkeypatch.setenv("UNDERCOVER_API_KEY", "local-test-key")
    monkeypatch.delenv("UNDERCOVER_AGENT_RUNTIME", raising=False)
    monkeypatch.setattr(entrypoint, "is_runtime", lambda: False)
    monkeypatch.setattr(entrypoint, "open_checkpoints", lambda: None)
    monkeypatch.setattr(entrypoint, "stop_interrupted_work", lambda: None)
    yield
    entrypoint.RUN_ACTIVE.update(value=False)
    entrypoint.RUN_KIND.update(value="")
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
    for name, provider in providers.items():
        if name in os.environ:
            monkeypatch.setenv(name, os.environ[name])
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


def test_first_health_request_initializes_credentials_and_resources_once(monkeypatch):
    calls = []

    def credentials():
        calls.append("identity")
        monkeypatch.setenv("UNDERCOVER_API_KEY", "runtime-key")

    monkeypatch.setattr(entrypoint, "is_runtime", lambda: True)
    monkeypatch.setattr(entrypoint, "load_runtime_credentials", credentials)
    monkeypatch.setattr(entrypoint, "open_checkpoints", lambda: calls.append("pool"))
    monkeypatch.setattr(
        entrypoint, "stop_interrupted_work", lambda: calls.append("recover")
    )
    entrypoint.INITIALIZATION.update(ready=False)
    client = TestClient(entrypoint.app)

    assert post(client, {"operation": "health"}, key=None).json() == {"healthy": True}
    assert post(client, {"operation": "health"}, key=None).json() == {"healthy": True}
    assert calls == ["identity", "pool", "recover"]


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
    monkeypatch.setattr(entrypoint, "stop_interrupted_work", lambda: None)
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
        post(
            client,
            {"operation": "start_dispatch", "agents": 2},
            key=None,
        ).status_code
        == 401
    )

    called = []
    monkeypatch.setattr(
        entrypoint,
        "start_dispatch",
        lambda request: called.append(request.agents) or {"accepted": True},
    )
    monkeypatch.setattr(entrypoint, "is_runtime", lambda: True)
    response = post(
        client,
        {"operation": "start_dispatch", "agents": 2},
        key=None,
    )
    assert response.json() == {"accepted": True}
    assert called == [2]


def test_unknown_and_malformed_operations_return_400():
    client = TestClient(entrypoint.app)
    unknown = post(client, {"operation": "run_the_world"})
    malformed = post(client, {"operation": "start_dispatch", "agents": 0})
    extra = post(client, {"operation": "resume_claim", "claim_id": "C1", "extra": 1})
    assert unknown.status_code == 400
    assert "Unknown agent operation" in unknown.text
    assert malformed.status_code == 400
    assert extra.status_code == 400


def test_dispatch_acceptance_and_refusal_are_nonblocking(monkeypatch):
    scheduled = []
    monkeypatch.setattr(entrypoint.dispatcher, "new_run", lambda _agents: "run-1")
    monkeypatch.setattr(
        entrypoint.dispatcher, "dispatch", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work, kind="": scheduled.append((name, work, kind)),
    )

    accepted = entrypoint.start_dispatch(entrypoint.StartDispatch(agents=3))
    refused = entrypoint.start_dispatch(entrypoint.StartDispatch(agents=1))
    assert accepted == {
        "accepted": True,
        "run_id": "run-1",
        "status": "in_progress",
    }
    assert refused == {"refused": "A dispatch is already running"}
    assert scheduled[0][0] == "dispatch"
    assert scheduled[0][2] == "dispatch"
    scheduled[0][1]()
    entrypoint._release_run()


def test_evaluation_claim_and_improvement_operations_accept_work(monkeypatch):
    scheduled = []

    class Backend:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, _path, json=None):
            assert json == {
                "dataset": "held_out",
                "size": "tiny",
                "concurrency": 4,
            }
            return SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {"run_id": "evaluation-1", "claim_ids": ["copy-1"]},
            )

    monkeypatch.setattr(
        entrypoint, "backend_client", lambda *_args, **_kwargs: Backend()
    )
    monkeypatch.setattr(
        entrypoint.dispatcher, "dispatch", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work, kind="": scheduled.append((name, work, kind)),
    )
    evaluation = entrypoint.start_evaluation(
        entrypoint.StartEvaluation(dataset="held_out", size="tiny", concurrency=4)
    )
    assert evaluation == {
        "accepted": True,
        "run_id": "evaluation-1",
        "status": "in_progress",
    }
    scheduled.pop()[1]()
    entrypoint._release_run()

    claim = entrypoint.run_claim_thread(entrypoint.ClaimRequest(claim_id="CLM-1001"))
    assert claim == {"accepted": True}
    assert entrypoint.run_claim_thread(
        entrypoint.ClaimRequest(claim_id="CLM-1001")
    ) == {"refused": "Claim is already being worked"}
    entrypoint.claim_agent.ACTIVE_CLAIMS.clear()

    start = entrypoint.start_improvement_round(
        entrypoint.ImprovementStart(round_id="round-1")
    )
    assert start == {
        "accepted": True,
        "round_id": "round-1",
        "status": "in_progress",
    }
    assert entrypoint.request_improvement_stop(
        entrypoint.ImprovementStop(round_id="round-1")
    ) == {"accepted": True, "round_id": "round-1", "status": "stopping"}
    scheduled.clear()
    entrypoint._release_run()


def test_resume_claim_reads_pause_and_rejects_a_claim_without_it(monkeypatch):
    claim = {
        "thread_id": "thread-1",
        "configuration": {"version": 1},
        "status": "decided",
        "paid_amount": 1200,
    }
    scheduled = []
    monkeypatch.setattr(entrypoint, "_claim_details", lambda _claim_id: claim)
    monkeypatch.setattr(entrypoint.claim_agent, "claim_is_paused", lambda *_args: True)
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work, kind="": scheduled.append((name, work, kind)),
    )

    accepted = entrypoint.resume_claim(entrypoint.ClaimRequest(claim_id="CLM-1001"))
    assert accepted == {"accepted": True}
    assert scheduled[0][0] == "resume:CLM-1001"
    entrypoint.claim_agent.ACTIVE_CLAIMS.clear()

    monkeypatch.setattr(entrypoint.claim_agent, "claim_is_paused", lambda *_args: False)
    refused = entrypoint.resume_claim(entrypoint.ClaimRequest(claim_id="CLM-1001"))
    assert refused == {"refused": "Claim is not paused for a handler response"}


def test_resume_improvement_records_review_before_background_work(monkeypatch):
    states = []
    scheduled = []

    class Round:
        def get_round(self):
            return {"status": "awaiting_approval", "history": []}

        def save_state(self, state):
            states.append(state)

    monkeypatch.setattr(entrypoint, "ImproverBackend", lambda _round_id: Round())
    monkeypatch.setattr(
        entrypoint,
        "_start_task",
        lambda name, work, kind="": scheduled.append((name, work, kind)),
    )

    result = entrypoint.resume_improvement_round(
        entrypoint.ImprovementResume(
            round_id="round-1",
            decision="reject",
            reason="Try a narrower rule.",
            handler="Dana",
        )
    )
    assert result == {"accepted": True, "round_id": "round-1", "status": "working"}
    assert states[0]["history"][0]["handler"] == "Dana"
    assert states[0]["history"][0]["reason"] == "Try a narrower rule."
    scheduled.clear()
    entrypoint._release_run()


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
