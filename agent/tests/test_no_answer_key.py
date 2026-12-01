"""Nothing from the handlers' answer key reaches either agent or the model.

A queue run on stub models records every request the agents make, every response
they receive and every prompt the model is given, while the backend holds scored
decisions. The answer key must not be read during the run, the scoring operations
must not be called, and none of its fields or the handlers' own wording may appear
in anything the agents saw.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agent import main
from agent.claim_agent import run_claim
from agent.queue_agent import run_queue
from agent.tests.conftest import Backend
from agent.tests.stubs import (
    StubModel,
    approve_and_pay,
    calls,
    claim_stub,
    decision,
    pay,
    read,
    say,
)
from backend import scoring
from backend.main import app

KEY_FIELDS = [
    "handler_decision",
    "handler_payout",
    "decision_correct",
    "payout_correct",
    "failure_class",
    "difficulty",
    "over_approval_limit",
    "decided_on",
]
AGENT_PATHS = {
    "/api/claims",
    "/api/claims/{id}",
    "/api/claims/{id}/decision",
    "/api/claims/{id}/fail",
    "/api/claims/{id}/file",
    "/api/claims/{id}/pay",
    "/api/claims/{id}/sections",
    "/api/claims/{id}/start",
    "/api/claims/{id}/steps",
    "/api/claims/{id}/usage",
    "/api/goods-types",
    "/api/instructions",
    "/api/runs",
    "/api/runs/{id}/finish",
    "/api/runs/{id}/todos",
    "/api/sections",
}


def handlers_words() -> list[str]:
    """The handlers' own reasons and notes on each claim, from the answer key."""
    key = json.loads(scoring.ANSWER_KEY.read_text(encoding="utf-8"))
    return [d["reason"] for d in key] + [d["tests"] for d in key if d["tests"]]


def shape(path: str) -> str:
    """Replace the id in a path, so that /api/claims/CLM-1001 reads /api/claims/{id}."""
    parts = path.split("?", maxsplit=1)[0].split("/")
    return "/".join(
        "{id}" if i == 3 and len(parts) > 3 else part  # noqa: PLR2004
        for i, part in enumerate(parts)
    )


class Recorder:
    """Everything the agents sent and received, and everything the model was given."""

    def __init__(self) -> None:
        self.paths: list[str] = []
        self.seen: list[str] = []


def recording(recorder: Recorder) -> type[Backend]:
    class RecordingBackend(Backend):
        def request(self, method: str, url: Any, *args: Any, **kwargs: Any) -> Any:  # type: ignore[override]
            response = super().request(method, url, *args, **kwargs)
            recorder.paths.append(shape(str(url)))
            recorder.seen.append(response.text)
            return response

    return RecordingBackend


def watched(recorder: Recorder, *replies: Any) -> StubModel:
    class Watched(StubModel):
        def _generate(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
            recorder.seen.extend(str(m.content) for m in messages)
            return super()._generate(messages, *args, **kwargs)

    return Watched(replies=iter(replies))


def test_nothing_from_the_answer_key_reaches_the_agents(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    # Some claims are already decided, so the backend holds scored decisions.
    for claim_id in ("CLM-1004", "CLM-1005"):
        run_claim(
            claim_id, "before", claim_stub(decision("approve", 100), say("Done."))
        )
    assert client.get("/api/accuracy").json()["claims"] == 2  # noqa: PLR2004

    recorder = Recorder()
    monkeypatch.setattr(main, "backend", lambda: recording(recorder)(app))
    key_reads = 0
    original = scoring.answer_key

    def counted() -> dict[str, Any]:
        nonlocal key_reads
        key_reads += 1
        return original()

    monkeypatch.setattr(scoring, "answer_key", counted)

    scripts = {
        "CLM-1001": [read("M7.8"), *approve_and_pay(420)],
        "CLM-1002": [decision("decline", 0), say("Declined.")],
        "CLM-1003": [decision("approve", 2400), pay(2400), say("Held.")],
    }
    queue = watched(
        recorder,
        calls(("list_waiting_claims", {})),
        calls(
            (
                "write_todos",
                {
                    "todos": [
                        {"task": f"Decide {c}", "status": "to_do", "claim_id": c}
                        for c in scripts
                    ]
                },
            )
        ),
        calls(("work_claims", {"claim_ids": list(scripts)})),
        say("Three claims worked."),
    )
    outcome = run_queue(
        3,
        queue,
        lambda claim_id: watched(recorder, say("W3, M5, W9"), *scripts[claim_id]),
    )
    assert outcome.status == "finished"
    assert len(outcome.reports) == 3  # noqa: PLR2004

    assert key_reads == 0
    assert set(recorder.paths) <= AGENT_PATHS
    assert "/api/results" not in recorder.paths
    assert "/api/accuracy" not in recorder.paths
    everything = "\n".join(recorder.seen)
    assert "You are Sherlock Holmes" in everything
    assert "You are the UnderCover Agent, working one" in everything
    for field in KEY_FIELDS:
        assert field not in everything, field
    for words in handlers_words():
        assert words not in everything, words[:60]


def test_customer_histories_never_include_a_claim_in_the_queue():
    queue = {
        c["claim_id"]
        for c in json.loads(Path("data/claims.json").read_text(encoding="utf-8"))
    }
    customers = json.loads(Path("data/customers.json").read_text(encoding="utf-8"))
    earlier = {p["claim_id"] for c in customers for p in c["previous_claims"]}
    assert queue
    assert not queue & earlier
