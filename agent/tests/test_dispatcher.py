"""Tests for no-model swarm dispatch."""

import threading
import time
from types import SimpleNamespace

from agent import dispatcher


class FakeResponse:
    def __init__(self, value):
        self.value = value

    def json(self):
        return self.value

    def raise_for_status(self):
        return None


class FakeBackend:
    def __init__(self, claims, run):
        self.claims = {claim["claim_id"]: claim for claim in claims}
        self.run = run
        self.configuration = run.get("configuration", {"version": 1})
        self.lock = threading.Lock()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def get(self, path):
        with self.lock:
            if path == "/api/claims":
                return FakeResponse(list(self.claims.values()))
            if path == f"/api/runs/{self.run['run_id']}":
                return FakeResponse(self.run)
            if path == "/api/runs/current":
                return FakeResponse(self.run)
            if path.startswith("/api/runs/"):
                return FakeResponse({"configuration": self.configuration})
            claim_id = path.rsplit("/", 1)[-1]
            return FakeResponse(self.claims[claim_id].copy())

    def post(self, path, json=None):
        payload = json or {}
        with self.lock:
            if path.endswith("/start"):
                claim_id = path.split("/")[-2]
                self.claims[claim_id]["status"] = "in_progress"
            elif path.endswith("/configuration"):
                claim_id = path.split("/")[-2]
                self.claims[claim_id]["configuration"] = payload["configuration"]
            elif path == "/api/model-usage":
                return FakeResponse({"status": "recorded"})
            elif "/claim-budget" in path:
                return FakeResponse({"allowed": True, "budget_left": 1})
            elif "/items/" in path:
                claim_id = path.rsplit("/", 1)[-1]
                item = next(i for i in self.run["items"] if i["claim_id"] == claim_id)
                item["status"] = payload["status"]
            elif path.endswith("/complete"):
                self.run["status"] = "complete"
                self.run["summary"] = payload["message"]
            return FakeResponse({"status": "ok"})


def test_dispatcher_fans_out_oldest_claims_with_bounded_concurrency(monkeypatch):
    claims = [
        {"claim_id": f"C{i}", "status": "waiting", "submitted_on": f"2026-01-0{i}"}
        for i in range(1, 6)
    ]
    run = {
        "run_id": "run-1",
        "status": "in_progress",
        "configuration": {"version": 1, "model": "openai/gpt-6-luna"},
        "items": [
            {"claim_id": claim["claim_id"], "description": "Review", "status": "to_do"}
            for claim in claims
        ],
    }
    fake = FakeBackend(claims, run)
    dispatcher.agent.ACTIVE_CLAIMS.clear()
    monkeypatch.setattr(dispatcher, "backend", lambda: fake)
    fake_model = SimpleNamespace(model_name="openai/gpt-6-luna")
    monkeypatch.setattr(
        dispatcher.agent, "model", lambda _configuration=None: fake_model
    )
    active = 0
    maximum = 0
    guard = threading.Lock()

    def work(_claim_id, _llm, _thread_id, context=None):
        nonlocal active, maximum
        assert context is not None
        assert context["run_id"] == "run-1"
        assert not context["evaluation"]
        assert context["configuration"] == fake.configuration
        with guard:
            active += 1
            maximum = max(maximum, active)
        time.sleep(0.02)
        with guard:
            active -= 1
        return "done"

    monkeypatch.setattr(dispatcher.agent, "work_claim", work)
    result = dispatcher.dispatch("run-1", 2)
    assert len(result["worked"]) == 5
    assert maximum == 2
    assert all(item["status"] == "in_progress" for item in run["items"])
    assert run["status"] == "complete"


def test_dispatcher_does_not_send_claim_held_for_signoff(monkeypatch):
    claim = {
        "claim_id": "C1",
        "status": "waiting_for_signoff",
        "submitted_on": "2026-01-01",
    }
    run = {"run_id": "run-2", "items": [{"claim_id": "C1", "status": "to_do"}]}
    fake = FakeBackend([claim], run)
    monkeypatch.setattr(dispatcher, "backend", lambda: fake)
    monkeypatch.setattr(dispatcher.agent, "work_claim", lambda *_args, **_kwargs: None)
    result = dispatcher.work_one({"run_id": "run-2", "claims": [claim]})
    assert result == {"results": ["C1"]}
    assert run["items"][0]["status"] == "handler"


def test_dispatcher_recovers_a_sent_back_claim_the_agent_did_not_receive(monkeypatch):
    claim = {
        "claim_id": "C1",
        "status": "sent_back",
        "submitted_on": "2026-01-01",
        "thread_id": "thread-c1",
        "configuration": {"version": 2},
        "pending_handler_note": {"note": "Check the other carrier's payment."},
    }
    run = {
        "run_id": "run-sent-back",
        "configuration": {"version": 2},
        "items": [{"claim_id": "C1", "status": "to_do"}],
    }
    fake = FakeBackend([claim], run)
    monkeypatch.setattr(dispatcher, "backend", lambda: fake)
    monkeypatch.setattr(dispatcher.agent, "model", lambda _configuration: "stub")
    worked = []

    def resume(claim_id, _model, thread_id, context=None):
        worked.append((claim_id, thread_id, context))
        fake.claims[claim_id]["decision"] = {"decision": "decline"}
        fake.claims[claim_id]["status"] = "decided"

    monkeypatch.setattr(dispatcher.agent, "work_claim", resume)
    result = dispatcher.work_one({"run_id": run["run_id"], "claims": [claim]})
    assert result == {"results": ["C1"]}
    assert worked[0][0:2] == ("C1", "thread-c1")
    assert fake.claims["C1"]["status"] == "decided"
    assert run["items"][0]["status"] == "done"
