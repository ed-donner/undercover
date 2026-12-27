"""A stub chat model for the agent's tests, which never call a real model."""

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class StubModel(BaseChatModel):
    """A chat model that gives scripted replies, or raises scripted errors."""

    replies: list[Any]
    prompts: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "stub"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.prompts.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


def call(name: str, call_id: str, **args: Any) -> dict[str, Any]:
    """One tool call, as a model would make it."""
    return {"name": name, "args": args, "id": call_id}


def calls(*tool_calls: dict[str, Any]) -> AIMessage:
    """A reply that makes these tool calls."""
    return AIMessage(content="", tool_calls=list(tool_calls))


def script(*replies: Any) -> StubModel:
    """A stub model that gives these replies in turn."""
    return StubModel(replies=list(replies))
