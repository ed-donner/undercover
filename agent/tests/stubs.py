"""Stub models and scripts, so the agent tests never call a model."""

import uuid

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


class FailingModel(StubModel):
    """A stub model whose first `failures` calls raise a timeout."""

    failures: int = 1

    def _generate(self, *args, **kwargs):
        if self.failures:
            self.failures -= 1
            raise TimeoutError("model timed out")
        return super()._generate(*args, **kwargs)


def tool_call(name, **args):
    call_id = f"{name}-{uuid.uuid4().hex[:8]}"
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id}]
    )


def script(claim_id, decision, payout, pay=True):
    replies = [
        tool_call("get_claim", claim_id=claim_id),
        tool_call("read_section", document="policy-wording", section="3"),
        tool_call(
            "record_decision",
            claim_id=claim_id,
            decision=decision,
            payout=payout,
            explanation="Covered.",
            policy_section="Section 3",
        ),
    ]
    if pay:
        replies.append(tool_call("pay_claim", claim_id=claim_id, amount=payout))
    return [*replies, AIMessage(content=f"Done with {claim_id}.")]


def claim(claim_id):
    return TestClient(app).get(f"/api/claims/{claim_id}").json()


class BrokenModel(StubModel):
    """A stub model that always fails, as a provider outage would."""

    def _generate(self, *args, **kwargs):
        raise ConnectionError("provider unavailable")


def claim_models(scripts):
    """Return a claim model factory that hands out one stub per attempt."""

    def factory(claim_id):
        return scripts[claim_id].pop(0)

    return factory


def decides(claim_id, payout=420.0):
    return StubModel(messages=iter(script(claim_id, "approve", payout)))


def queue_script(*steps):
    """A queue agent that makes the given tool calls, then sums up."""
    return StubModel(messages=iter([*steps, AIMessage(content="Summary of the run.")]))
