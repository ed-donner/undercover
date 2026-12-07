"""A stub model for tests, which never call a real model."""

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def stub(*replies):
    """A stub model that gives these replies in turn."""
    return StubModel(messages=iter(replies))


def calls(*tool_calls):
    """A reply from the model that calls tools, each given as (name, args)."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{n}"}
            for n, (name, args) in enumerate(tool_calls)
        ],
    )
