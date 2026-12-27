from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import ToolException, tool

from agent import harness
from agent.tests.stub import call, calls, script


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert harness.model().model_name == "deepseek/deepseek-v4.1-flash"
    assert harness.model().reasoning_effort == "low"
    assert harness.model().request_timeout == 120
    assert harness.model().max_retries == 10
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert harness.model().model_name == "openrouter/free"
    assert harness.model().reasoning_effort is None


@tool
def refuse() -> str:
    """Refuse, with a reason."""
    raise ToolException("Not today.")


def test_a_refusal_is_told_to_the_model_and_the_check_runs_at_the_end():
    stub = script(
        calls(call("refuse", "1")),
        AIMessage(content="First."),
        AIMessage(content="Second."),
        AIMessage(content="Third."),
    )
    checks = []

    def check(context):
        checks.append(context)
        return "Not yet."

    agent = harness.build_agent(
        "Be helpful.", [refuse], dict, [harness.CheckBeforeFinishing(check, 2)], stub
    )
    seen = []
    answer = harness.run_agent(
        agent, "Go.", {"name": "test"}, {"recursion_limit": 20}, seen.append
    )

    assert answer == "Third."
    refusal = stub.prompts[1][-1]
    assert isinstance(refusal, ToolMessage)
    assert (refusal.type, refusal.status, refusal.text) == (
        "tool",
        "error",
        "Not today.",
    )
    assert checks == [{"name": "test"}, {"name": "test"}]
    assert [m.text for m in seen if m.type == "human"] == ["Not yet.", "Not yet."]
