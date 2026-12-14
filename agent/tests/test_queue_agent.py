from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import client, main, queue_agent
from backend.main import app
from backend.seed import ensure_database


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class SequenceChatModel(GenericFakeChatModel):
    """A chat model that delegates each call to a handler based on messages."""

    handler: Callable[[list], AIMessage]

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        msg = self.handler(messages)
        self.messages = iter([msg])
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


@pytest.fixture(autouse=True)
def isolated_backend(tmp_path, monkeypatch):
    """Use an isolated SQLite DB and TestClient for every queue agent test."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "queue.db"))
    ensure_database()
    monkeypatch.setattr(client, "backend", lambda: TestClient(app))


def _decide_reply(claim_id: str, payout: float = 100.0) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "record_decision",
                "args": {
                    "claim_id": claim_id,
                    "decision": "approve",
                    "payout": payout,
                    "rationale": "Covered under policy wording and manual.",
                    "policy_section": "Section 3",
                },
                "id": f"dec-{claim_id}",
            }
        ],
    )


def test_queue_run_with_cap_todos_and_duplicate_guard():
    queue_replies = iter(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "list_waiting_claims", "args": {}, "id": "q1"}],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "update_todos",
                        "args": {
                            "todos": [
                                {
                                    "claim_id": "CLM-1001",
                                    "title": "Decide CLM-1001",
                                    "status": "to_do",
                                    "note": "",
                                },
                                {
                                    "claim_id": "CLM-1002",
                                    "title": "Decide CLM-1002",
                                    "status": "to_do",
                                    "note": "",
                                },
                            ]
                        },
                        "id": "q2",
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1001"},
                        "id": "q3",
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1001"},
                        "id": "q3-dup",
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1002"},
                        "id": "q4",
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1003"},
                        "id": "q5-overcap",
                    }
                ],
            ),
            AIMessage(
                content="",
                tool_calls=[{"name": "list_waiting_claims", "args": {}, "id": "q6"}],
            ),
            AIMessage(content="Worked 2 capped claims."),
        ]
    )

    def handle_claim(messages):
        text = str(messages[-1].content)
        if "Decide claim CLM-1001" in text:
            return _decide_reply("CLM-1001", 420.0)
        if "Decide claim CLM-1002" in text:
            return _decide_reply("CLM-1002", 250.0)
        return AIMessage(content="Finished claim.")

    claim_llm = SequenceChatModel(messages=iter([]), handler=handle_claim)
    result = main.run_cli(
        ["--cap", "2"],
        llm=StubModel(messages=queue_replies),
        claim_llm=claim_llm,
    )
    assert result["status"] == "completed"
    assert len(result["todos"]) == 2
    assert all(todo["status"] == "done" for todo in result["todos"])

    http = TestClient(app)
    assert http.get("/api/claims/CLM-1001").json()["status"] == "decided"
    assert http.get("/api/claims/CLM-1002").json()["status"] == "decided"
    # Cap left CLM-1003 and remaining claims waiting
    assert http.get("/api/claims/CLM-1003").json()["status"] == "waiting"
    assert len(main.waiting_claim_ids()) == 23


def test_failed_claim_retries_and_double_failure_leaves_for_handler():
    clm1_calls = 0

    def handle_claim(messages):
        nonlocal clm1_calls
        text = str(messages[-1].content)
        if "Recorded approve" in text:
            return AIMessage(content="Recorded.")
        if "Decide claim CLM-1001" in text:
            clm1_calls += 1
            if clm1_calls == 1:
                return AIMessage(content="First attempt could not decide.")
            return _decide_reply("CLM-1001", 300.0)
        if "Decide claim CLM-1002" in text:
            raise RuntimeError("Persistent model error")
        if "Decide claim CLM-1003" in text:
            return _decide_reply("CLM-1003", 150.0)
        return AIMessage(content="Finished.")

    # Queue model only works CLM-1001 once (fails -> requeued) and CLM-1002 once,
    # leaving CLM-1001 retry, CLM-1002 2nd failure, and CLM-1003 missed within cap=3
    queue_replies = iter(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1001"},
                        "id": "q1",
                    },
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1002"},
                        "id": "q2",
                    },
                ],
            ),
            AIMessage(content="Initial pass done."),
        ]
    )

    claim_llm = SequenceChatModel(messages=iter([]), handler=handle_claim)
    run = queue_agent.run_queue(
        cap=3,
        llm=StubModel(messages=queue_replies),
        claim_llm=claim_llm,
    )
    assert run["status"] == "completed"

    http = TestClient(app)
    # CLM-1001 failed once, returned to waiting, and succeeded on retry
    clm1 = http.get("/api/claims/CLM-1001").json()
    assert clm1["status"] == "decided"
    assert clm1["attempts"] == 1
    # CLM-1002 failed twice and was left for a handler without stopping the run
    clm2 = http.get("/api/claims/CLM-1002").json()
    assert clm2["status"] == "left_for_handler"
    assert clm2["attempts"] == 2
    # CLM-1003 was missed by the queue LLM and caught by missed-claim reconciliation
    assert http.get("/api/claims/CLM-1003").json()["status"] == "decided"
    assert len(main.waiting_claim_ids()) == 22

    todo_statuses = {t["claim_id"]: t["status"] for t in run["todos"]}
    assert todo_statuses["CLM-1001"] == "done"
    assert todo_statuses["CLM-1002"] == "left_for_handler"
    assert todo_statuses["CLM-1003"] == "done"


def test_single_claim_cli():
    queue_replies = iter(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "work_claim",
                        "args": {"claim_id": "CLM-1004"},
                        "id": "q1",
                    }
                ],
            ),
            AIMessage(content="Completed CLM-1004."),
        ]
    )

    def handle_claim(messages):
        if "Decide claim CLM-1004" in str(messages[-1].content):
            return _decide_reply("CLM-1004", 186.0)
        return AIMessage(content="Done.")

    result = main.run_cli(
        ["CLM-1004"],
        llm=StubModel(messages=queue_replies),
        claim_llm=SequenceChatModel(messages=iter([]), handler=handle_claim),
    )
    assert result["target_claim_id"] == "CLM-1004"
    assert TestClient(app).get("/api/claims/CLM-1004").json()["status"] == "decided"
    assert len(main.waiting_claim_ids()) == 24
