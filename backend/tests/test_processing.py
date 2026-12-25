"""Dispatch through real ASGI background tasks with API-backed stub agents."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID

import httpx
import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agent import main
from agent.tests.stubs import StubModel, call, scripted
from backend import processing
from backend.main import create_app
from backend.tests.test_workflow import CLAIM


class ObserveAcceptance:
    def __init__(self, app: ASGIApp, signal: Event):
        self.app = app
        self.signal = signal

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def observed(message: Message) -> None:
            await send(message)
            if (
                scope["type"] == "http"
                and scope["path"].endswith("/process")
                and message["type"] == "http.response.start"
                and message["status"] == 202
            ):
                self.signal.set()

        await self.app(scope, receive, observed)


@pytest.fixture
def dispatch(tmp_path, monkeypatch):
    seen = []
    accepted = Event()
    app = create_app(tmp_path / "dispatch.sqlite3", model_factory=lambda _: scripted())
    app.add_middleware(ObserveAcceptance, signal=accepted)
    with TestClient(app) as client:

        def handle(request):
            seen.append((request.method, request.url.path))
            response = client.request(
                request.method,
                str(request.url),
                content=request.content,
                headers=dict(request.headers),
            )
            return httpx.Response(
                response.status_code,
                content=response.content,
                headers={"content-type": "application/json"},
            )

        def backend():
            return httpx.Client(
                base_url="http://testserver", transport=httpx.MockTransport(handle)
            )

        monkeypatch.setattr(main, "backend", backend)
        yield client, seen, accepted


def test_202_is_sent_before_slow_agent_finishes_and_api_stays_responsive(dispatch):
    client, seen, accepted = dispatch
    entered, release = Event(), Event()

    def factory(_):
        messages = list(scripted().messages)

        def paused():
            entered.set()
            assert release.wait(5)
            yield from messages

        return StubModel(messages=paused())

    client.app.state.processor.model_factory = factory
    with ThreadPoolExecutor(max_workers=1) as pool:
        response = pool.submit(client.post, f"{CLAIM}/process")
        try:
            assert accepted.wait(3)
            assert entered.wait(3)
            assert not response.done()
            assert client.get("/api/health").status_code == 200
            current = client.get(CLAIM).json()
            assert current["state"] == "in_progress"
            assert current["decision"] is None
            assert client.get("/api/claims").status_code == 200
        finally:
            release.set()
        result = response.result(timeout=5)
    assert result.status_code == 202
    assert set(result.json()) == {"claim_id", "thread_id", "state"}
    assert result.json()["claim_id"] == "CLM-1001"
    assert result.json()["state"] == "in_progress"
    assert UUID(result.json()["thread_id"]).version == 4
    claim = client.get(CLAIM).json()
    assert claim["payment"]["amount"] == "420.00"
    assert claim["decision"]["thread_id"] == result.json()["thread_id"]
    assert ("GET", "/api/instructions") in seen
    assert ("GET", "/api/policies/POL-2001") in seen
    events = client.get(f"{CLAIM}/activity").json()
    assert len([e for e in events if e["kind"] == "run_started"]) == 1
    assert client.post(f"{CLAIM}/process").status_code == 409


@pytest.mark.parametrize("error", [KeyError("private-key"), ValueError("private-key")])
def test_bad_configuration_does_not_reserve_or_leak_details(dispatch, error):
    client, _, _ = dispatch

    def invalid(_):
        raise error

    client.app.state.processor.model_factory = invalid
    result = client.post(f"{CLAIM}/process")
    assert result.status_code == 503
    assert "private-key" not in result.text
    assert client.get(CLAIM).json()["state"] == "waiting"
    assert client.get(CLAIM).json()["thread_id"] is None
    assert client.get(f"{CLAIM}/activity").json() == []


def test_unknown_and_started_claims_are_checked_before_configuration(dispatch):
    client, _, _ = dispatch

    def unexpected(_):
        raise AssertionError("Must not configure a model for an unavailable claim")

    client.app.state.processor.model_factory = unexpected
    assert client.post("/api/claims/missing/process").status_code == 404
    client.post(f"{CLAIM}/start", json={"thread_id": "cli"})
    assert client.post(f"{CLAIM}/process").status_code == 409
    assert len(client.get(f"{CLAIM}/activity").json()) == 1


def test_process_openapi_has_no_body_and_explicit_accepted_response(dispatch):
    client, _, _ = dispatch
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/api/claims/{claim_id}/process"]["post"]
    assert operation["operationId"] == "process_claim"
    assert "requestBody" not in operation
    assert operation["parameters"][0]["required"] is True
    assert "202" in operation["responses"]


def test_agent_failure_is_visible_once_and_leaves_no_fabricated_result(dispatch):
    client, _, _ = dispatch
    client.app.state.processor.model_factory = lambda _: StubModel(
        messages=iter([AIMessage(content="Stopped")])
    )
    assert client.post(f"{CLAIM}/process").status_code == 202
    current = client.get(CLAIM).json()
    assert current["state"] == "in_progress"
    assert current["run_failed"] is True
    assert current["decision"] is None
    assert current["payment"] is None
    events = client.get(f"{CLAIM}/activity").json()
    assert len([e for e in events if e["kind"] == "run_failure"]) == 1


def test_failure_after_decision_preserves_pending_signoff(dispatch):
    client, _, _ = dispatch

    def factory(_):
        stub = scripted("1000.01")
        messages = list(stub.messages)
        messages.insert(-1, call("pay_claim", {"amount": "1000.01"}, "blocked"))
        return StubModel(messages=iter(messages))

    client.app.state.processor.model_factory = factory
    assert client.post(f"{CLAIM}/process").status_code == 202
    current = client.get(CLAIM).json()
    assert current["state"] == "waiting_for_sign_off"
    assert current["decision"]["outcome"] == "approve"
    assert current["payment"] is None
    assert current["run_failed"] is True


def test_scheduling_failure_is_persisted_after_reservation(dispatch, monkeypatch):
    client, _, _ = dispatch

    def unavailable(*args, **kwargs):
        raise RuntimeError("Private scheduling failure")

    monkeypatch.setattr(BackgroundTasks, "add_task", unavailable)
    result = client.post(f"{CLAIM}/process")
    assert result.status_code == 503
    assert "Private" not in result.text
    current = client.get(CLAIM).json()
    assert current["state"] == "in_progress"
    assert current["run_failed"] is True
    assert current["decision"] is None
    assert client.get(f"{CLAIM}/activity").json()[-1]["kind"] == "run_failure"


def test_runner_records_failure_when_api_client_cannot_be_created(
    dispatch, monkeypatch
):
    client, _, _ = dispatch

    def unavailable(*args):
        raise httpx.ConnectError("Private connection details")

    monkeypatch.setattr(processing, "run_reserved", unavailable)
    assert client.post(f"{CLAIM}/process").status_code == 202
    assert client.get(CLAIM).json()["run_failed"] is True
    assert "Private" not in client.get(f"{CLAIM}/activity").json()[-1]["summary"]


@pytest.mark.parametrize("competitor", ["process", "start"])
def test_competing_dispatch_and_cli_requests_have_one_owner(
    dispatch, monkeypatch, competitor
):
    client, _, _ = dispatch
    scheduled = []
    monkeypatch.setattr(
        BackgroundTasks, "add_task", lambda *args, **kwargs: scheduled.append(args)
    )

    def reserve(source):
        if source == "dashboard":
            return client.post(f"{CLAIM}/process")
        body = {"thread_id": "cli"} if competitor == "start" else None
        return client.post(f"{CLAIM}/{competitor}", json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(reserve, ["dashboard", "competitor"]))
    assert len([r for r in responses if r.status_code == 409]) == 1
    assert len([r for r in responses if r.status_code in {200, 202}]) == 1
    current = client.get(CLAIM).json()
    events = client.get(f"{CLAIM}/activity").json()
    assert len(events) == 1
    assert events[0]["thread_id"] == current["thread_id"]
    assert len(scheduled) == int(current["thread_id"] != "cli")


def test_default_factory_uses_existing_agent_model_configuration(monkeypatch):
    stub = scripted()
    monkeypatch.setattr(processing, "model", lambda: stub)
    assert processing.configured_model("CLM-1001") is stub


def test_persistence_failure_is_logged_without_private_exception_text(
    dispatch, monkeypatch, caplog
):
    client, _, _ = dispatch

    def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("private database details")

    monkeypatch.setattr(processing.Workflow, "add_activity", unavailable)
    processing.record_failure(
        client.app.state.store, "CLM-1001", "thread", RuntimeError()
    )
    assert "Could not record failure for CLM-1001 (OperationalError)" in caplog.text
    assert "private database details" not in caplog.text
