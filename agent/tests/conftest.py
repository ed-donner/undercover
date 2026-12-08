import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import api, main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class FailingModel(StubModel):
    """A chat model whose provider always fails."""

    def _generate(self, *args, **kwargs):
        raise RuntimeError("Provider error")


@pytest.fixture(autouse=True)
def test_backend(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "test.db"))
    monkeypatch.setattr(api, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)


def call(name, args, call_id="1"):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def decision(payout, verdict="approve", claim_id="CLM-1001"):
    return call(
        "record_decision",
        {
            "claim_id": claim_id,
            "decision": verdict,
            "payout": payout,
            "reason": "Covered delay with receipts.",
            "policy_section": "3. Trip Delay",
        },
    )


def new_run(cap=25):
    return api.post("/api/runs", {"cap": cap})["run_id"]


def stub(*replies):
    return StubModel(messages=iter(replies))


def failing():
    return FailingModel(messages=iter([]))
