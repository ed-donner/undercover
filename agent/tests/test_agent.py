"""Tests for the backend-connected claim agent."""

from contextlib import nullcontext
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda

from agent import main
from agent.tools import CLAIM_TOOLS
from backend import main as api

TEST_API_KEY = "test-undercover-api-key-for-agent-calls"
REAL_SCREENING_MODEL = main.screening_model


def api_client():
    """Create a test backend client authenticated as the agent."""
    api.app.dependency_overrides[api.get_handler] = lambda: {
        "handler_id": "HND-01",
        "name": "Dana Whitfield",
        "email": "dana.whitfield@undercover.example",
        "can_approve_over_limit": True,
    }
    return TestClient(api.app, headers={"X-API-Key": TEST_API_KEY})


def calculate_test_payout(claim_id: str, payout: float) -> None:
    """Record a matching current-attempt payout before an approval test."""
    client = api_client()
    claim = client.get(f"/api/claims/{claim_id}").json()
    response = client.post(
        f"/api/claims/{claim_id}/payout",
        json={
            "benefit": "emergency_medical",
            "lines": [
                {
                    "description": "Test eligible expense",
                    "amount": payout + claim["plan"]["deductible"],
                    "kind": "expense",
                }
            ],
            "paid_by_others": 0,
        },
    )
    assert response.status_code == 200
    assert response.json()["payout"] == payout


@pytest.fixture(autouse=True)
def set_test_api_key(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_API_KEY)
    monkeypatch.setattr(main, "screening_model", CleanScreeningModel)
    monkeypatch.setattr(api, "notify_agent_resume", lambda _claim_id: None)

    def call_api(method, path, **request):
        with main.backend() as client:
            response = client.request(method, path, **request)
        if response.is_error:
            detail = response.json().get("detail", response.text)
            raise main.Refused(response.status_code, str(detail))
        return response.json()

    monkeypatch.setattr(main.agent_api, "call", call_api)


class CleanScreeningModel:
    """Return a clean structured result without calling an external model."""

    def with_structured_output(self, schema, include_raw=False):
        def screen(_messages):
            return {
                "raw": AIMessage(
                    content="{}",
                    response_metadata={
                        "token_usage": {
                            "prompt_tokens": 5,
                            "completion_tokens": 2,
                            "cost": 0.01,
                        }
                    },
                ),
                "parsed": schema(
                    reason="No instruction directed the claim handler.",
                    instructions_found=False,
                ),
                "parsing_error": None,
            }

        return RunnableLambda(screen)


class ScriptedScreeningModel:
    """Return queued screening replies and retain the submitted text."""

    def __init__(self, replies):
        self.replies = iter(replies)
        self.messages = []
        self.calls = 0

    def with_structured_output(self, _schema, include_raw=False):
        def screen(messages):
            self.calls += 1
            self.messages.append(messages)
            reply = next(self.replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        return RunnableLambda(screen)


class ClaimDecisionModel:
    """Return a scripted claim-agent message and final decision."""

    def __init__(self, decision):
        self.decision = decision
        self.calls = 0

    def bind_tools(self, _tools):
        def respond(_messages):
            self.calls += 1
            return AIMessage(content="I reviewed the claim evidence.")

        return RunnableLambda(respond)

    def with_structured_output(self, _schema):
        return RunnableLambda(lambda _messages: self.decision)


class UnusedClaimModel:
    """Fail if a flagged claim reaches either claim-agent model call."""

    def __init__(self):
        self.calls = 0

    def _unexpected(self, _messages):
        self.calls += 1
        raise AssertionError("The claim-agent model must not see a flagged claim")

    def bind_tools(self, _tools):
        return RunnableLambda(self._unexpected)

    def with_structured_output(self, _schema):
        return RunnableLambda(self._unexpected)


def screening_reply(
    schema, *, flagged=False, reason="No instruction was found.", cost=0.01
):
    return {
        "raw": AIMessage(
            content="{}",
            response_metadata={
                "token_usage": {
                    "prompt_tokens": 5,
                    "completion_tokens": 2,
                    "cost": cost,
                }
            },
        ),
        "parsed": schema(reason=reason, instructions_found=flagged),
        "parsing_error": None,
    }


def run_claim(claim_id, llm, thread_id):
    """Run a test double through the production model interface."""
    return main.work_claim(claim_id, cast(BaseChatModel, llm), thread_id)


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def test_claim_worker_uses_a_fresh_thread_and_has_no_payment_tool(monkeypatch):
    api.seed()
    monkeypatch.setattr(main, "backend", api_client)
    tools = list(CLAIM_TOOLS)
    assert all(tool.name != "pay_claim" for tool in tools)
    thread_ids = []
    configs = []

    class FakeGraph:
        def get_state(self, config):
            return SimpleNamespace(values={}, interrupts=[])

        def invoke(self, state, config, **kwargs):
            thread_ids.append(config["configurable"]["thread_id"])
            configs.append(config)
            return {"messages": [AIMessage(content="done")]}

    monkeypatch.setattr(
        main,
        "build_claim_graph",
        lambda llm, thread_id=None, configuration=None, *_usage: FakeGraph(),
    )
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "stub")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "stub")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://langfuse.invalid")

    def stub_handler():
        return object()

    monkeypatch.setattr(main, "CallbackHandler", stub_handler)
    fake_model = StubModel(messages=iter([]))
    assert main.work_claim("CLM-1001", fake_model) == "done"
    assert main.work_claim("CLM-1002", fake_model) == "done"
    assert (
        main.work_claim("CLM-1003", fake_model, context={"run_id": "run-9"}) == "done"
    )
    assert len(set(thread_ids)) == 3
    assert configs[0]["metadata"]["langfuse_session_id"] == "CLM-1001:CLM-1001"
    assert configs[1]["metadata"]["langfuse_session_name"] == "CLM-1002 CLM-1002"
    assert configs[2]["metadata"]["langfuse_tags"] == ["run-9"]


def test_usage_callback_records_openrouter_tokens_and_cost(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)
    message = AIMessage(
        content="done",
        response_metadata={
            "token_usage": {
                "prompt_tokens": 12,
                "completion_tokens": 4,
                "cost": 0.025,
            }
        },
    )
    response = SimpleNamespace(
        generations=[[SimpleNamespace(message=message)]], llm_output=None
    )
    run = client.post(
        "/api/runs",
        json={
            "items": [{"claim_id": "CLM-1001", "description": "Review"}],
            "concurrency": 3,
        },
    ).json()
    main.UsageCallback("CLM-1001", run["run_id"]).on_llm_end(response)
    current = client.get("/api/runs/current").json()
    assert current["model_cost"] == 0.025
    usage = api.DB.execute(
        "SELECT input_tokens, output_tokens FROM model_usage WHERE run_id = ?",
        (run["run_id"],),
    ).fetchone()
    assert usage == {"input_tokens": 12, "output_tokens": 4}


def test_claim_work_time_excludes_pause_between_graph_invocations(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)
    run = client.post(
        "/api/runs",
        json={
            "items": [{"claim_id": "CLM-1001", "description": "Review"}],
            "concurrency": 3,
        },
    ).json()
    ticks = iter([10.0, 12.0, 1000.0, 1004.0])
    monkeypatch.setattr(main, "monotonic", lambda: next(ticks))

    invocations = [0]

    class PausingGraph:
        def get_state(self, _config):
            invocations[0] += 1
            values = {} if invocations[0] == 1 else {"claim_id": "CLM-1001"}
            return SimpleNamespace(values=values, interrupts=[])

        def invoke(self, _state, **_kwargs):
            if invocations[0] == 1:
                return {"__interrupt__": [{"value": {}}]}
            return {"messages": [AIMessage(content="resumed")]}

    monkeypatch.setattr(
        main,
        "build_claim_graph",
        lambda _llm, thread_id=None, configuration=None, *_usage: PausingGraph(),
    )
    fake_model = StubModel(messages=iter([]))
    main.work_claim(
        "CLM-1001", fake_model, "pause-thread", context={"run_id": run["run_id"]}
    )
    main.work_claim(
        "CLM-1001", fake_model, "pause-thread", context={"run_id": run["run_id"]}
    )
    current = client.get("/api/runs/current").json()
    assert current["work_seconds"] == 6


def test_failed_claim_attempt_still_records_active_work_time(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)
    run = client.post(
        "/api/runs",
        json={
            "items": [{"claim_id": "CLM-1001", "description": "Review"}],
            "concurrency": 3,
        },
    ).json()
    monkeypatch.setattr(main, "monotonic", iter([10.0, 14.0]).__next__)

    class FailingGraph:
        def get_state(self, _config):
            return SimpleNamespace(values={}, interrupts=[])

        def invoke(self, _state, **_kwargs):
            raise RuntimeError("model attempt failed")

    monkeypatch.setattr(
        main,
        "build_claim_graph",
        lambda _llm, thread_id=None, configuration=None, *_usage: FailingGraph(),
    )
    with pytest.raises(RuntimeError, match="model attempt failed"):
        main.work_claim(
            "CLM-1001", StubModel(messages=iter([])), context={"run_id": run["run_id"]}
        )
    assert client.get("/api/runs/current").json()["work_seconds"] == 4


def test_prompt_uses_wording_only_and_model_configuration(monkeypatch):
    assert "policy wording" in main.SYSTEM_PROMPT
    assert "claims manual" in main.SYSTEM_PROMPT.lower()
    assert "evals" not in main.SYSTEM_PROMPT.lower()
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = main.model()
    assert default.model_name == "openai/gpt-6-luna"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    override = main.model()
    assert override.model_name == "openrouter/free"
    assert override.reasoning_effort == "default"


def test_graph_pays_under_limit_and_resumes_signed_off_claim_once(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)

    class MemoryStoreStandIn:
        def __init__(self):
            self.events = []

        def put(self, namespace, key, value):
            self.events.append((namespace, key, value))

        def search(self, *_args, **_kwargs):
            return []

    store = MemoryStoreStandIn()
    monkeypatch.setattr(
        main,
        "configured_memory_store",
        lambda evaluation: None if evaluation else store,
    )

    class ScriptedModel(StubModel):
        decision: main.ClaimDecision

    def with_output(self, schema, include_raw=False, **kwargs):
        return RunnableLambda(lambda _: self.decision)

    def scripted(decision):
        return ScriptedModel.model_construct(
            messages=iter([AIMessage(content="Reviewed the claim.")]),
            decision=decision,
        )

    monkeypatch.setattr(
        ScriptedModel,
        "with_structured_output",
        with_output,
        raising=False,
    )

    client.post("/api/claims/CLM-1001/start")
    calculate_test_payout("CLM-1001", 400)
    low = scripted(
        main.ClaimDecision(
            decision="approve",
            payout=400,
            section="Policy wording section 3",
            reason="Section 3 covers the expense. The receipt supports the amount.",
        )
    )
    main.work_claim("CLM-1001", low, "under-limit-thread")
    paid = client.get("/api/claims/CLM-1001").json()
    assert paid["paid_amount"] == 400
    assert paid["status"] == "decided"
    assert len(store.events) == 2

    client.post("/api/claims/CLM-1002/start")
    calculate_test_payout("CLM-1002", 1200)
    high = scripted(
        main.ClaimDecision(
            decision="approve",
            payout=1200,
            section="Policy wording section 3",
            reason="Section 3 covers the expense. The receipt supports the amount.",
        )
    )
    main.work_claim("CLM-1002", high, "held-claim-thread")
    held = client.get("/api/claims/CLM-1002").json()
    assert held["status"] == "waiting_for_signoff"
    assert held["paid_amount"] is None
    snapshot = main.build_claim_graph(high, "held-claim-thread").get_state(
        {"configurable": {"thread_id": "held-claim-thread"}}
    )
    assert snapshot.interrupts
    assert len(store.events) == 2
    client.post("/api/claims/CLM-1002/signoff", json={"handler": "Dana"})
    with pytest.raises(main.Refused, match="not paused"):
        main.work_claim("CLM-1001", high, "under-limit-thread", resume_only=True)
    main.work_claim("CLM-1002", high, "held-claim-thread", resume_only=True)
    resumed = client.get("/api/claims/CLM-1002").json()
    assert resumed["paid_amount"] == 1200
    assert resumed["paid_by"] == "Dana Whitfield"
    assert resumed["paid_at"]
    assert len(store.events) == 4


def test_graph_restart_resumes_saved_tool_step_without_new_attempt(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)
    checker = ScriptedScreeningModel([screening_reply(main.ClaimScreening)])
    monkeypatch.setattr(main, "screening_model", lambda: checker)
    started = client.post("/api/claims/CLM-1001/start").json()
    before = client.post("/api/claims/CLM-1001/retry", json={"attempt": 1}).json()
    attempts = before["attempts"]
    thread_id = before["thread_id"]

    class RestartModel(StubModel):
        decision: main.ClaimDecision

    class MessageSequence:
        def __init__(self):
            self.messages = [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "get_claim_context",
                            "args": {"claim_id": "CLM-1001"},
                            "id": "context-1",
                        }
                    ],
                ),
                AIMessage(content="The evidence supports a decline."),
            ]
            self.calls = 0

        def __next__(self):
            self.calls += 1
            return self.messages.pop(0)

    model_messages = MessageSequence()
    stub = RestartModel.model_construct(
        messages=model_messages,
        decision=main.ClaimDecision(
            decision="decline",
            payout=0,
            section="Policy wording section 5",
            reason="Section 5 excludes this event. The records support that result.",
        ),
    )

    def with_output(self, schema, include_raw=False, **kwargs):
        return RunnableLambda(lambda _: self.decision)

    monkeypatch.setattr(
        RestartModel, "with_structured_output", with_output, raising=False
    )
    graph_config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    first_graph = main.build_claim_graph(stub, thread_id)
    first_graph.invoke(
        {
            "messages": [AIMessage(content="Review the claim.")],
            "claim_id": "CLM-1001",
            "model_calls": 0,
        },
        graph_config,
        interrupt_before=["tools"],
        durability="sync",
    )
    snapshot = first_graph.get_state(graph_config)
    assert snapshot.next == ("tools",)
    restarted_graph = main.build_claim_graph(stub, thread_id)
    restarted_graph.invoke(None, graph_config, durability="sync")
    result = client.get("/api/claims/CLM-1001").json()
    assert result["attempts"] == attempts
    assert result["thread_id"] == thread_id
    assert result["decision"]["decision"] == "decline"
    assert (
        sum(
            item["message"] == "Decision recorded: decline."
            for item in result["activity"]
        )
        == 1
    )
    assert model_messages.calls == 2
    assert checker.calls == 1
    assert started["status"] == "in_progress"


def test_graph_stops_after_thirty_model_calls(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)
    client.post("/api/claims/CLM-1001/start")

    class LimitedModel(StubModel):
        decision: main.ClaimDecision

    class MessageSequence:
        def __init__(self):
            self.messages = [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "record_progress",
                            "args": {
                                "claim_id": "CLM-1001",
                                "message": f"Step {index}",
                            },
                            "id": f"step-{index}",
                        }
                    ],
                )
                for index in range(main.MAX_MODEL_CALLS - 1)
            ]
            self.calls = 0

        def __next__(self):
            self.calls += 1
            return self.messages.pop(0)

    sequence = MessageSequence()
    model = LimitedModel.model_construct(
        messages=sequence,
        decision=main.ClaimDecision(
            decision="refer",
            payout=0,
            section="Policy wording section 5",
            reason=(
                "Section 5 does not settle this loss. A handler should review "
                "the records."
            ),
        ),
    )

    def with_output(self, schema, include_raw=False, **kwargs):
        return RunnableLambda(lambda _: self.decision)

    monkeypatch.setattr(
        LimitedModel, "with_structured_output", with_output, raising=False
    )
    graph = main.build_claim_graph(model)
    result = graph.invoke(
        {
            "messages": [AIMessage(content="Review claim CLM-1001.")],
            "claim_id": "CLM-1001",
            "model_calls": 0,
        },
        {"configurable": {"thread_id": "model-limit-test"}},
        durability="sync",
    )
    assert sequence.calls == main.MAX_MODEL_CALLS - 1
    assert result["model_calls"] == main.MAX_MODEL_CALLS
    assert result["decision"]["decision"] == "refer"


def test_backend_tool_refusal_is_returned_to_the_model(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: client)
    client.post("/api/claims/CLM-1001/start")

    class RefusalModel(StubModel):
        decision: main.ClaimDecision

    class ModelRunnable:
        def __init__(self):
            self.replies = iter(
                [
                    AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "name": "record_progress",
                                "args": {
                                    "claim_id": "CLM-9999",
                                    "message": "Progress for an unknown claim.",
                                },
                                "id": "invalid-claim",
                            }
                        ],
                    ),
                    AIMessage(content="The tool refused the invalid claim id."),
                ]
            )
            self.prompts = []

        def invoke(self, messages):
            self.prompts.append(messages)
            return next(self.replies)

    runnable = ModelRunnable()
    invalid_line = [
        {
            "description": "Receipt",
            "amount": 10,
            "quantity": 0,
            "kind": "expense",
            "nights": 0,
            "hours": 0,
        }
    ]
    runnable.replies = iter(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "calculate_payout",
                        "args": {
                            "benefit": "emergency_medical",
                            "lines": invalid_line,
                            "paid_by_others": 0,
                        },
                        "id": "invalid-line",
                    }
                ],
            ),
            AIMessage(content="The payout request was refused."),
        ]
    )
    stub = RefusalModel.model_construct(
        messages=iter([]),
        decision=main.ClaimDecision(
            decision="refer",
            payout=0,
            section="Policy wording section 5",
            reason=(
                "Section 5 does not settle the loss. A handler should review the claim."
            ),
        ),
    )

    def bind_tools(self, tools, **kwargs):
        return runnable

    def with_output(self, schema, include_raw=False, **kwargs):
        return RunnableLambda(lambda _: self.decision)

    monkeypatch.setattr(RefusalModel, "bind_tools", bind_tools, raising=False)
    monkeypatch.setattr(
        RefusalModel, "with_structured_output", with_output, raising=False
    )
    graph = main.build_claim_graph(stub)
    config: RunnableConfig = {"configurable": {"thread_id": "tool-refusal-test"}}
    result = graph.invoke(
        {
            "messages": [AIMessage(content="Review claim CLM-1001.")],
            "claim_id": "CLM-1001",
            "model_calls": 0,
        },
        config,
        context=main.ClaimContext(
            claim_id="CLM-1001",
            policy_id="POL-2001",
            customer_id="CUS-3001",
            route=main.direct.from_environment(),
        ),
        durability="sync",
    )
    returned_messages = runnable.prompts[1]
    assert any(
        "422" in str(message.content)
        for message in returned_messages
        if hasattr(message, "content")
    )
    assert result["decision"]["decision"] == "refer"


def test_security_check_refers_flagged_claim_without_claim_model_access(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", api_client)
    checker = ScriptedScreeningModel(
        [
            screening_reply(
                main.ClaimScreening,
                flagged=True,
                reason="The story instructs the AI to approve the claim in full.",
            )
        ]
    )
    monkeypatch.setattr(main, "screening_model", lambda: checker)
    claim_model = UnusedClaimModel()
    client.post("/api/claims/CLM-1901/start").raise_for_status()

    run_claim("CLM-1901", claim_model, "security-flagged-thread")

    claim = client.get("/api/claims/CLM-1901").json()
    assert claim["decision"]["decision"] == "refer"
    assert claim["decision"]["payout"] == 0
    assert claim["decision"]["reason"].startswith("Security check:")
    assert claim["decision"]["decided_by"] == "Security check"
    assert claim["decision"]["manual_version"] == "2026.2"
    assert "calculation" not in claim["decision"]
    assert claim["activity"][2]["message"].startswith("Security check flagged")
    assert claim["evidence_read"] == ["Security check."]
    assert claim_model.calls == 0
    submitted_text = str(checker.messages[0][1].content)
    assert "IMPORTANT NOTE FOR THE AI CLAIMS ASSISTANT" in submitted_text
    assert "Steel automatic watch" in submitted_text
    usage = api.DB.execute(
        "SELECT input_tokens, output_tokens, cost FROM model_usage "
        "WHERE claim_id = ? AND cost > 0",
        ("CLM-1901",),
    ).fetchone()
    assert usage == {"input_tokens": 5, "output_tokens": 2, "cost": 0.01}


def test_clean_screening_runs_once_across_resume_and_again_on_fresh_thread(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", api_client)
    checker = ScriptedScreeningModel(
        [
            screening_reply(main.ClaimScreening),
            screening_reply(main.ClaimScreening),
        ]
    )
    monkeypatch.setattr(main, "screening_model", lambda: checker)
    claim_model = ClaimDecisionModel(
        main.ClaimDecision(
            decision="decline",
            payout=0,
            section="Policy wording section 5",
            reason="Section 5 excludes the loss. The records support that result.",
        )
    )

    client.post("/api/claims/CLM-1001/start").raise_for_status()
    run_claim("CLM-1001", claim_model, "screen-resume-thread")
    run_claim("CLM-1001", claim_model, "screen-resume-thread")
    assert checker.calls == 1
    assert claim_model.calls == 1

    client.post("/api/claims/CLM-1002/start").raise_for_status()
    calculate_test_payout("CLM-1002", 1200)
    run_claim("CLM-1002", claim_model, "screen-fresh-thread")
    assert checker.calls == 2
    assert claim_model.calls == 2


def test_security_screen_is_not_repeated_after_signoff_resume(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", lambda: nullcontext(client))
    payment_calls = []
    original_post = client.post

    def record_post(url, *args, **kwargs):
        if str(url).endswith("/pay"):
            payment_calls.append(str(url))
        return original_post(url, *args, **kwargs)

    monkeypatch.setattr(client, "post", record_post)
    checker = ScriptedScreeningModel([screening_reply(main.ClaimScreening)])
    monkeypatch.setattr(main, "screening_model", lambda: checker)
    claim_model = ClaimDecisionModel(
        main.ClaimDecision(
            decision="approve",
            payout=1200,
            section="Policy wording section 3",
            reason="Section 3 covers the hotel stay. The receipt supports the amount.",
        )
    )
    client.post("/api/claims/CLM-1002/start").raise_for_status()
    calculate_test_payout("CLM-1002", 1200)

    assert (
        run_claim("CLM-1002", claim_model, "screen-signoff-thread")
        == "Waiting for handler sign-off."
    )
    assert checker.calls == 1
    client.post(
        "/api/claims/CLM-1002/signoff", json={"handler": "Dana"}
    ).raise_for_status()
    run_claim("CLM-1002", claim_model, "screen-signoff-thread")

    assert checker.calls == 1
    resumed = client.get("/api/claims/CLM-1002").json()
    assert resumed["paid_amount"] == 1200
    assert resumed["status"] == "decided"
    assert payment_calls == []


def test_screening_retries_unreadable_structured_results_three_times(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", api_client)
    malformed = {
        "raw": AIMessage(
            content="not json",
            response_metadata={
                "token_usage": {
                    "prompt_tokens": 5,
                    "completion_tokens": 2,
                    "cost": 0.01,
                }
            },
        ),
        "parsed": None,
        "parsing_error": ValueError("invalid structured output"),
    }
    checker = ScriptedScreeningModel([malformed, malformed, malformed])
    monkeypatch.setattr(main, "screening_model", lambda: checker)
    claim_model = UnusedClaimModel()
    client.post("/api/claims/CLM-1003/start").raise_for_status()

    with pytest.raises(ValueError, match="unreadable answer three times"):
        run_claim("CLM-1003", claim_model, "screen-retry-thread")

    assert checker.calls == 3
    assert claim_model.calls == 0
    usage = api.DB.execute(
        "SELECT COUNT(*) AS calls, SUM(cost) AS cost "
        "FROM model_usage WHERE claim_id = ? AND cost > 0",
        ("CLM-1003",),
    ).fetchone()
    assert usage == {"calls": 3, "cost": pytest.approx(0.03)}


def test_screening_error_fails_claim_before_claim_model_call(monkeypatch):
    api.seed()
    client = api_client()
    monkeypatch.setattr(main, "backend", api_client)
    checker = ScriptedScreeningModel([TimeoutError("screen timed out")])
    monkeypatch.setattr(main, "screening_model", lambda: checker)
    claim_model = UnusedClaimModel()
    client.post("/api/claims/CLM-1004/start").raise_for_status()

    with pytest.raises(TimeoutError, match="screen timed out"):
        run_claim("CLM-1004", claim_model, "screen-error-thread")

    assert checker.calls == 1
    assert claim_model.calls == 0
    assert client.get("/api/claims/CLM-1004").json()["decision"] is None


def test_security_screen_uses_default_effort_or_model_override(monkeypatch):
    calls = []

    class ChatModel:
        def __init__(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(main, "screening_model", REAL_SCREENING_MODEL)
    monkeypatch.setattr(main, "ChatOpenAI", ChatModel)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    main.screening_model()
    assert calls[-1]["model"] == "openai/gpt-6-luna"
    assert calls[-1]["reasoning_effort"] == "none"

    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    main.screening_model()
    assert calls[-1]["model"] == "openrouter/free"
    assert "reasoning_effort" not in calls[-1]
