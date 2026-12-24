"""Tests for the agent service boundary."""

import threading
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from agent import service


def test_agent_service_accepts_work_and_resume(monkeypatch):
    calls = []
    claim = {
        "thread_id": "thread-1",
        "configuration": {"version": 1},
        "status": "decided",
        "paid_amount": 1200,
    }
    posts = []
    monkeypatch.setattr(
        service, "run_thread", lambda claim_id: calls.append(claim_id) or "resumed"
    )
    monkeypatch.setattr(service.agent, "claim_is_paused", lambda *_args: True)
    threads = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return claim

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def get(self, _path):
            return Response()

        def post(self, path):
            posts.append(path)
            claim["status"] = "in_progress"
            return Response()

    monkeypatch.setattr(service, "backend_client", lambda *_args, **_kwargs: Client())

    class BackgroundThread:
        def __init__(self, target, args, daemon):
            threads.append((target, args, daemon))

        def start(self):
            return None

    monkeypatch.setattr(service.threading, "Thread", BackgroundThread)
    service.agent.ACTIVE_CLAIMS.clear()
    client = TestClient(service.app)
    assert client.post("/claims/CLM-1001/run").json() == {"result": "resumed"}
    assert client.post("/claims/CLM-1001/resume").json() == {"accepted": True}
    assert calls == ["CLM-1001"]
    assert threads[0][1] == ("CLM-1001",)

    monkeypatch.setattr(service.agent, "claim_is_paused", lambda *_args: False)
    refused = client.post("/claims/CLM-1001/resume")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Claim is not paused for a handler response"

    claim["status"] = "sent_back"
    monkeypatch.setattr(service.agent, "claim_is_paused", lambda *_args: True)
    assert client.post("/claims/CLM-1001/resume").json() == {"accepted": True}
    assert posts == ["/api/claims/CLM-1001/start"]


def test_agent_service_requires_api_key_to_start(monkeypatch):
    monkeypatch.setattr(service, "load_dotenv", lambda **_kwargs: None)
    monkeypatch.delenv("UNDERCOVER_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="UNDERCOVER_API_KEY is missing"):
        service.main()


def test_agent_service_reads_thread_and_returns_backend_errors(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"thread_id": "thread-1"}

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def get(self, path):
            return Response()

    calls = []
    monkeypatch.setattr(service.httpx, "Client", lambda **kwargs: Client())

    def stub_model(_configuration=None):
        return object()

    monkeypatch.setattr(service.agent, "model", stub_model)
    monkeypatch.setattr(
        service.agent,
        "work_claim",
        lambda claim_id, llm, thread_id, **_kwargs: calls.append(thread_id) or "ok",
    )
    assert service.run_thread("CLM-1001") == "ok"
    assert calls == ["thread-1"]

    monkeypatch.setattr(
        service,
        "run_thread",
        lambda claim_id: (_ for _ in ()).throw(httpx.ConnectError("offline")),
    )
    assert TestClient(service.app).post("/claims/CLM-1001/run").status_code == 502


def test_agent_service_main_loads_env_and_uses_configured_port(monkeypatch):
    calls = []
    monkeypatch.setattr(service, "load_dotenv", lambda **kwargs: None)
    monkeypatch.setattr(
        service.uvicorn, "run", lambda *args, **kwargs: calls.append(kwargs)
    )
    monkeypatch.setenv("UNDERCOVER_API_KEY", "test-undercover-api-key")
    monkeypatch.setenv("UNDERCOVER_AGENT_PORT", "8003")
    service.main()
    assert calls[0]["port"] == 8003


def test_dispatch_start_is_nonblocking_and_rejects_a_second_run(monkeypatch):
    service.RUN_ACTIVE["value"] = False
    monkeypatch.setattr(service.dispatcher, "new_run", lambda concurrency: "run-1")
    threads = []

    class BackgroundThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args
            self.daemon = daemon

        def start(self):
            threads.append((self.target, self.args))

    monkeypatch.setattr(service.threading, "Thread", BackgroundThread)
    client = TestClient(service.app)
    response = client.post("/dispatch", json={"concurrency": 4})
    assert response.json() == {"run_id": "run-1", "status": "in_progress"}
    assert threads[0][1] == ("run-1", 4)
    assert client.post("/dispatch", json={"concurrency": 2}).status_code == 409
    monkeypatch.setattr(service.dispatcher, "dispatch", lambda run_id, n: None)
    service.run_dispatch("run-1", 4)
    assert service.RUN_ACTIVE["value"] is False


def test_evaluation_copy_creation_allows_remote_database_latency(monkeypatch):
    calls = []
    service.RUN_ACTIVE["value"] = False

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"run_id": "eval-1", "claim_ids": ["copy-1"]}

    class Client:
        def __init__(self, **kwargs):
            calls.append({"timeout": kwargs["timeout"]})

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, path, json=None):
            calls.append({"path": path, "body": json})
            return Response()

    class BackgroundThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args
            self.daemon = daemon

        def start(self):
            return None

    monkeypatch.setattr(service.httpx, "Client", Client)
    monkeypatch.setattr(service.threading, "Thread", BackgroundThread)
    response = TestClient(service.app).post(
        "/evaluations",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    )
    assert response.json() == {"run_id": "eval-1", "status": "in_progress"}
    assert calls[-1] == {
        "path": "/api/evaluations/create",
        "body": {"dataset": "held_out", "size": "tiny", "concurrency": 5},
    }
    assert calls[-2]["timeout"] == 60
    service.RUN_ACTIVE["value"] = False


def test_improvement_service_starts_and_releases_the_shared_run_lock(monkeypatch):
    service.RUN_ACTIVE["value"] = False
    service.RUN_KIND["value"] = ""
    threads = []

    class BackgroundThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args
            self.daemon = daemon

        def start(self):
            threads.append((self.target, self.args))

    monkeypatch.setattr(service.threading, "Thread", BackgroundThread)
    client = TestClient(service.app)
    started = client.post("/improvements/start", json={"round_id": "round-1"})
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    assert client.post("/dispatch", json={"concurrency": 2}).status_code == 409
    calls = []
    monkeypatch.setattr(service.improver, "run_round", calls.append)
    threads[0][0](*threads[0][1])
    assert calls == ["round-1"]
    assert service.RUN_ACTIVE["value"] is False


def test_paused_round_allows_dispatch_and_evaluation_between_reviews(monkeypatch):
    service.RUN_ACTIVE["value"] = False
    service.RUN_KIND["value"] = ""
    paused_round = {"status": "working"}
    threads = []
    dispatches = []

    class BackgroundThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args
            self.daemon = daemon

        def start(self):
            threads.append((self.target, self.args))

    class EvaluationResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"run_id": "evaluation-1", "claim_ids": ["copy-1"]}

    class BackendClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, _path, json=None):
            assert json == {
                "dataset": "held_out",
                "size": "tiny",
                "concurrency": 2,
            }
            return EvaluationResponse()

    monkeypatch.setattr(service.threading, "Thread", BackgroundThread)
    monkeypatch.setattr(service.httpx, "Client", BackendClient)
    monkeypatch.setattr(
        service.improver,
        "run_round",
        lambda _round_id: paused_round.update(status="awaiting_approval"),
    )
    client = TestClient(service.app)
    assert (
        client.post("/improvements/start", json={"round_id": "round-pause"}).status_code
        == 200
    )
    target, args = threads.pop()
    target(*args)
    assert paused_round["status"] == "awaiting_approval"
    assert service.RUN_ACTIVE["value"] is False

    monkeypatch.setattr(service.dispatcher, "new_run", lambda _concurrency: "run-1")
    monkeypatch.setattr(
        service.dispatcher,
        "dispatch",
        lambda *args, **kwargs: dispatches.append((args, kwargs)),
    )
    assert client.post("/dispatch", json={"concurrency": 2}).status_code == 200
    target, args = threads.pop()
    target(*args)
    assert dispatches == [(("run-1", 2), {})]
    assert paused_round["status"] == "awaiting_approval"

    assert (
        client.post(
            "/evaluations",
            json={"dataset": "held_out", "size": "tiny", "concurrency": 2},
        ).status_code
        == 200
    )
    target, args = threads.pop()
    target(*args)
    assert dispatches[-1] == (
        ("evaluation-1", 2, ["copy-1"]),
        {"evaluation": True},
    )
    assert paused_round["status"] == "awaiting_approval"
    assert service.RUN_ACTIVE["value"] is False


def test_improvement_service_rejects_conflicts_and_records_failed_round(monkeypatch):
    service.RUN_ACTIVE["value"] = True
    service.RUN_KIND["value"] = "evaluation"
    response = TestClient(service.app).post(
        "/improvements/start", json={"round_id": "round-2"}
    )
    assert response.status_code == 409
    assert "evaluation" in response.json()["detail"]

    service.RUN_ACTIVE["value"] = False
    states = []

    class Backend:
        def __init__(self, _round_id):
            pass

        def get_round(self):
            return {"status": "working"}

        def save_state(self, state):
            states.append(state)
            return state

    monkeypatch.setattr(service, "ImproverBackend", Backend)
    monkeypatch.setattr(
        service.improver,
        "run_round",
        lambda _round_id: (_ for _ in ()).throw(RuntimeError("stub failure")),
    )
    service.run_improvement("round-2")
    assert states == [{"status": "failed", "error": "RuntimeError: stub failure"}]
    assert service.RUN_ACTIVE["value"] is False


def test_improvement_service_records_review_before_resuming(monkeypatch):
    service.RUN_ACTIVE["value"] = False
    service.RUN_KIND["value"] = ""
    states = []
    calls = []

    class Backend:
        def __init__(self, _round_id):
            pass

        def get_round(self):
            return {"status": "awaiting_approval", "history": []}

        def save_state(self, state):
            states.append(state)
            return state

    class BackgroundThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args
            self.daemon = daemon

        def start(self):
            calls.append((self.target, self.args))

    monkeypatch.setattr(service, "ImproverBackend", Backend)
    monkeypatch.setattr(service.threading, "Thread", BackgroundThread)
    monkeypatch.setattr(
        service.improver,
        "resume_round",
        lambda round_id, decision, reason: calls.append((round_id, decision, reason)),
    )
    response = TestClient(service.app).post(
        "/improvements/round-3/resume",
        json={
            "decision": "reject",
            "reason": "Try a narrower rule.",
            "handler": "Dana",
        },
    )
    assert response.status_code == 200
    assert states[0]["review_handler"] == "Dana"
    assert states[0]["history"][0]["reason"] == "Try a narrower rule."
    target, args = calls[0]
    target(*args)
    assert calls[1] == ("round-3", "reject", "Try a narrower rule.")
    assert service.RUN_ACTIVE["value"] is False


def test_improvement_service_stop_ack_and_startup_recovery(monkeypatch):
    service.RUN_ACTIVE["value"] = False
    assert TestClient(service.app).post("/improvements/round-4/stop").json() == {
        "round_id": "round-4",
        "status": "stopping",
    }
    calls = []

    class Client:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, path):
            calls.append(path)
            return SimpleNamespace(raise_for_status=lambda: None)

    monkeypatch.setattr(service.httpx, "Client", Client)
    service.stop_interrupted_runs()
    assert calls[1:] == ["/api/runs/stop-active", "/api/improvements/stop-interrupted"]


def test_run_lock_stays_held_until_in_flight_improvement_finishes(monkeypatch):
    service.RUN_ACTIVE["value"] = False
    service.RUN_KIND["value"] = ""
    entered = threading.Event()
    release = threading.Event()

    def in_flight(_round_id):
        entered.set()
        assert release.wait(3)

    monkeypatch.setattr(service.improver, "run_round", in_flight)
    client = TestClient(service.app)
    assert (
        client.post(
            "/improvements/start", json={"round_id": "round-in-flight"}
        ).status_code
        == 200
    )
    assert entered.wait(2)
    assert client.post("/dispatch", json={"concurrency": 2}).status_code == 409
    assert service.RUN_ACTIVE["value"] is True

    release.set()
    deadline = time.monotonic() + 2
    while service.RUN_ACTIVE["value"] and time.monotonic() < deadline:
        time.sleep(0.005)
    assert service.RUN_ACTIVE["value"] is False
    assert service.RUN_KIND["value"] == ""
