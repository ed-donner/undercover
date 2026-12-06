import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from pydantic import Field

from agent import main
from backend import db
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    prompts: list[str] = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.prompts.append(messages[0].text)
        return super()._generate(messages, stop, run_manager, **kwargs)


def call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": name}])


def script(claim_id, decision, payout, reply="Done."):
    """The replies of a model that works one claim through to the end."""
    replies = [
        call("get_claim", claim_id=claim_id),
        call("get_policy_wording"),
        call(
            "record_decision",
            claim_id=claim_id,
            decision=decision,
            payout=payout,
            reason="It is covered.",
            policy_section="Section 3, Trip Delay",
        ),
    ]
    if decision == "approve":
        replies.append(call("pay_claim", claim_id=claim_id, amount=payout))
    return [*replies, AIMessage(content=reply)]


def stub(*scripts):
    return StubModel(messages=iter([m for s in scripts for m in s]))


@pytest.fixture(autouse=True)
def backend(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "test.db"))
    db.seed()
    client = TestClient(app)
    monkeypatch.setattr(main, "backend", lambda: client)
    return client
