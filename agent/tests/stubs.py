"""Stub models for the agent's tests, which never call a real model."""

from collections.abc import Iterable, Iterator
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

USAGE = {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
BILLED = {"token_usage": {"cost": 0.0001}}


class StubModel(BaseChatModel):
    """A chat model that gives scripted replies, raising any exception in the script."""

    replies: Iterator[AIMessage | Exception]

    @property
    def _llm_type(self) -> str:
        return "stub"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "StubModel":  # type: ignore[override]
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def stub(*replies: AIMessage | Exception) -> StubModel:
    return StubModel(replies=iter(replies))


def endless(replies: Iterable[AIMessage | Exception]) -> StubModel:
    return StubModel(replies=iter(replies))


def calls(*tool_calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """A reply from the model that calls tools."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{name}-{n}"}
            for n, (name, args) in enumerate(tool_calls)
        ],
        usage_metadata=USAGE,  # type: ignore[arg-type]
        response_metadata=BILLED,
    )


def say(text: str) -> AIMessage:
    """A final reply from the model."""
    return AIMessage(
        content=text,
        usage_metadata=USAGE,  # type: ignore[arg-type]
        response_metadata=BILLED,
    )


def decision(choice: str, payout: float, reason: str = "The reason.") -> AIMessage:
    return calls(
        (
            "record_decision",
            {
                "decision": choice,
                "payout": payout,
                "calculation": "The arithmetic",
                "reason": reason,
                "policy_section": "Section 3, Trip Delay",
            },
        )
    )


def pay(amount: float) -> AIMessage:
    return calls(("pay_claim", {"amount": amount}))


def read(*section_ids: str) -> AIMessage:
    return calls(("read_sections", {"section_ids": list(section_ids)}))


def detective(*section_ids: str) -> AIMessage:
    """The detective's reply: section ids only."""
    return say(", ".join(section_ids))


def claim_stub(*replies: AIMessage | Exception) -> StubModel:
    """A claim agent's model: the detective chooses W3 and M5, then the replies."""
    return stub(detective("W3", "M5"), *replies)


def approve_and_pay(payout: float) -> list[AIMessage]:
    """A claim agent's script, after the detective, for an approval it pays."""
    return [decision("approve", payout), pay(payout), say("Paid.")]
