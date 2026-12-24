"""Explicit CLI retries use the API and never guess after ambiguous responses."""

import httpx
import pytest
from langchain_core.messages import AIMessage

from agent import cli, main
from agent.tests.stubs import StubModel, scripted

CLAIM = "/api/claims/CLM-1001"


def failed(api):
    with pytest.raises(RuntimeError):
        main.run(
            "CLM-1001",
            "failed-1",
            StubModel(messages=iter([AIMessage(content="No decision")])),
        )
    assert api.get(CLAIM).json()["run_failed"] is True


def test_retry_cli_saves_decision_with_new_thread_and_retains_history(
    api, monkeypatch, capsys
):
    failed(api)
    before = api.get(f"{CLAIM}/activity").json()
    monkeypatch.setattr(main, "model", scripted)
    assert cli.main(["CLM-1001", "--retry"]) == 0
    assert "CLM-1001: approve" in capsys.readouterr().out
    claim = api.get(CLAIM).json()
    assert claim["thread_id"] != "failed-1"
    assert claim["decision"]["thread_id"] == claim["thread_id"]
    assert claim["payment"]["amount"] == "420.00"
    assert claim["run_failed"] is False
    events = api.get(f"{CLAIM}/activity").json()
    assert events[: len(before)] == before
    assert len([e for e in events if e["kind"] == "retry_requested"]) == 1
    assert len([e for e in events if e["kind"] == "run_started"]) == 2


def test_second_failure_requires_a_new_explicit_retry(api):
    failed(api)
    with pytest.raises(RuntimeError):
        main.retry(
            "CLM-1001",
            "failed-2",
            StubModel(messages=iter([AIMessage(content="Still no decision")])),
        )
    claim = api.get(CLAIM).json()
    assert claim["run_failed"] is True
    assert claim["thread_id"] == "failed-2"
    assert claim["decision"] is None
    assert main.retry("CLM-1001", "succeeded", scripted()).startswith(
        "CLM-1001: approve"
    )
    events = api.get(f"{CLAIM}/activity").json()
    assert [e["thread_id"] for e in events if e["kind"] == "run_failure"] == [
        "failed-1",
        "failed-2",
    ]


def test_retry_without_id_is_usage_error_and_does_not_read_backend(monkeypatch, capsys):
    def no_request():
        raise AssertionError("Usage errors must not reach the API")

    monkeypatch.setattr(cli, "backend", no_request)
    monkeypatch.setattr(main, "backend", no_request)
    with pytest.raises(SystemExit) as error:
        cli.main(["--retry"])
    assert error.value.code == 2
    assert "--retry requires a claim ID" in capsys.readouterr().err


@pytest.mark.parametrize("state", ["waiting", "healthy", "historical", "decided"])
def test_ineligible_retry_never_constructs_model(api, monkeypatch, capsys, state):
    if state == "decided":
        main.run("CLM-1001", "decided", scripted())
    elif state != "waiting":
        api.post(f"{CLAIM}/start", json={"thread_id": "active"})
    if state == "historical":
        with api.app.state.store.connect() as db:
            api.app.state.store.event(
                db, "CLM-1001", "old", "run_failure", "Historical failure"
            )

    def unexpected_model():
        raise AssertionError("Must not construct a model for an ineligible retry")

    monkeypatch.setattr(main, "model", unexpected_model)
    before = api.get(CLAIM).json()
    assert cli.main(["CLM-1001", "--retry"]) == 1
    assert "not eligible" in capsys.readouterr().err
    assert api.get(CLAIM).json() == before


@pytest.mark.parametrize("key", [None, ""])
def test_missing_or_empty_config_does_not_reserve_attempt(
    api, monkeypatch, capsys, key
):
    failed(api)
    before = api.get(f"{CLAIM}/activity").json()
    if key is None:
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    else:
        monkeypatch.setenv("OPENROUTER_API_KEY", key)
    assert cli.main(["CLM-1001", "--retry"]) == 1
    assert "No new attempt was reserved" in capsys.readouterr().err
    assert api.get(CLAIM).json()["thread_id"] == "failed-1"
    assert api.get(f"{CLAIM}/activity").json() == before


def test_competing_retry_gets_conflict_without_invoking_model(api, monkeypatch):
    failed(api)
    actual = main.reserve_retry

    def competing(client, claim_id, body):
        actual(client, claim_id, {**body, "thread_id": "winner"})
        return actual(client, claim_id, body)

    monkeypatch.setattr(main, "reserve_retry", competing)

    def no_execution(*args, **kwargs):
        raise AssertionError("A losing reservation must not execute a model")

    monkeypatch.setattr(main, "execute", no_execution)
    with pytest.raises(main.RetryError, match="Retry conflict"):
        main.retry("CLM-1001", "loser", scripted())
    assert api.get(CLAIM).json()["thread_id"] == "winner"


def test_lost_accepted_response_is_not_retried_or_executed(api, monkeypatch):
    failed(api)
    factory = main.backend

    def backend():
        client = factory()
        original = client.post

        def post(url, **kwargs):
            response = original(url, **kwargs)
            if str(url).endswith("/retry"):
                raise httpx.ReadTimeout("Response lost after reservation")
            return response

        monkeypatch.setattr(client, "post", post)
        return client

    monkeypatch.setattr(main, "backend", backend)

    def no_execution(*args, **kwargs):
        raise AssertionError("Ambiguous reservation must not invoke a model")

    monkeypatch.setattr(main, "execute", no_execution)
    with pytest.raises(main.RetryError, match="uncertain"):
        main.retry("CLM-1001", "reserved", scripted())
    claim = api.get(CLAIM).json()
    assert claim["thread_id"] == "reserved"
    assert claim["run_failed"] is False
    events = api.get(f"{CLAIM}/activity").json()
    assert len([e for e in events if e["kind"] == "retry_requested"]) == 1


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(503),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"claim_id": "wrong"}),
    ],
)
def test_ambiguous_reservation_responses_are_reported(response):
    with (
        httpx.Client(
            base_url="http://testserver",
            transport=httpx.MockTransport(lambda _: response),
        ) as client,
        pytest.raises(main.RetryError, match="uncertain"),
    ):
        main.reserve_retry(
            client, "CLM-1001", {"failed_thread_id": "old", "thread_id": "new"}
        )


def test_queue_skips_failed_claims_and_retry_failure_exits_nonzero(
    api, monkeypatch, capsys
):
    failed(api)
    for number in range(1002, 1026):
        api.post(f"/api/claims/CLM-{number}/start", json={"thread_id": "active"})
    assert cli.main([]) == 0
    assert "No waiting claims" in capsys.readouterr().out

    def failed_model():
        return StubModel(messages=iter([AIMessage(content="No decision")]))

    monkeypatch.setattr(main, "model", failed_model)
    assert cli.main(["CLM-1001", "--retry"]) == 1
    assert "retry failed (RuntimeError)" in capsys.readouterr().err
    assert api.get(CLAIM).json()["run_failed"] is True


def test_instruction_failure_before_reservation_leaves_attempt_unchanged(
    api, monkeypatch
):
    failed(api)

    def offline(*args):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(main, "instructions", offline)
    with pytest.raises(main.RetryError, match="No new attempt was reserved"):
        main.retry("CLM-1001", "unreserved", scripted())
    assert api.get(CLAIM).json()["thread_id"] == "failed-1"


def test_execute_cannot_run_a_retired_attempt(api):
    failed(api)
    with (
        main.backend() as client,
        pytest.raises(RuntimeError, match="no longer available"),
    ):
        main.execute(client, "CLM-1001", "failed-1", scripted())
    events = api.get(f"{CLAIM}/activity").json()
    assert len([e for e in events if e["kind"] == "run_failure"]) == 1


def test_backend_tool_failure_persists_endpoint_and_status(api):
    with pytest.raises(httpx.HTTPStatusError):
        main.run(
            "CLM-1001",
            "http-error",
            StubModel(
                messages=iter(
                    [
                        AIMessage(
                            content="",
                            tool_calls=[
                                {
                                    "name": "pay_claim",
                                    "args": {"amount": "1"},
                                    "id": "1",
                                }
                            ],
                        ),
                    ]
                )
            ),
        )
    summary = api.get(f"{CLAIM}/activity").json()[-1]["summary"]
    assert "POST /api/claims/CLM-1001/payment returned HTTP 409" in summary
    assert api.get(CLAIM).json()["run_failed"] is True
