"""Stubbed tests for improver tools, round decisions and usage."""

import contextvars
from types import SimpleNamespace

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import improver


class StubBackend:
    """Small improvement API stand-in for tool and verdict tests."""

    def __init__(self, round_id: str = "round-1") -> None:
        self.round_id = round_id
        self.saved: list[dict] = []
        self.verdicts: list[dict] = []
        self.record = {
            "round_id": round_id,
            "configuration_version": 1,
            "recipe_version": 1,
            "settings": {
                "objectives": {"accuracy": 0.65, "grade": 1.0},
                "noise": {
                    "accuracy": 0.1,
                    "grade": 0.15,
                    "cost_per_claim": 0.1,
                    "seconds_per_claim": 0.1,
                },
                "tolerance": {
                    "accuracy": 0.1,
                    "grade": 0.15,
                    "cost_per_claim": 0.25,
                    "seconds_per_claim": 0.25,
                },
            },
            "tried_version": 2,
            "evaluation_runs": [],
        }
        self.baseline = {
            "decision_accuracy": 0.7,
            "grade": 1.5,
            "model_cost_per_claim": 0.02,
            "time_per_claim": 2,
        }
        self.held_out_scores = [self.baseline, self.baseline]
        self.estimated_cost = {"queue": 0.4, "held_out": 0.2}
        self.budget_left = 0.5
        self.estimates = []

    def read_results(self) -> dict:
        return {
            "models_allowed": {"model-a": {"reasoning_efforts": ["low"]}},
            "held_out_scores": self.held_out_scores,
        }

    def get_round(self) -> dict:
        return self.record

    def current_recipe(self) -> dict:
        return {"recipe": "Read results, then propose a change."}

    def save_state(self, update: dict) -> dict:
        self.saved.append(update)
        return update

    def propose_configuration(self, proposal: dict) -> dict:
        self.saved.append(proposal)
        return {"version": 2}

    def propose_recipe(self, proposal: dict) -> dict:
        self.saved.append(proposal)
        return {"version": 2}

    def estimate_evaluations(
        self, dataset: str, configuration_version: int, count: int = 1
    ) -> dict:
        self.estimates.append((dataset, configuration_version, count))
        return {
            "estimated_cost": self.estimated_cost[dataset] * count,
            "budget_left": self.budget_left,
        }

    def start_evaluation(self, dataset: str, configuration_version: int) -> dict:
        return {"run_id": f"{dataset}-run", "claim_ids": ["copy-1"]}

    def get_evaluation(self, evaluation_id: str) -> dict:
        return {"run_id": evaluation_id, "status": "complete", "metrics": {}}

    def get_run(self, run_id: str) -> dict:
        return {"run_id": run_id, "status": "complete", "items": []}

    def complete_run(self, run_id: str, message: str) -> dict:
        return {"run_id": run_id, "message": message}

    def clear_evaluation(self, evaluation_id: str) -> dict:
        return {"run_id": evaluation_id, "cleared": True}

    def save_verdict(self, verdict: dict) -> dict:
        self.verdicts.append(verdict)
        return verdict


def test_improver_tools_are_separate_and_reject_invalid_models():
    backend = StubBackend()
    tools = improver._tools(backend, "round-1")
    assert [item.name for item in tools] == [
        "read_results",
        "propose_change",
        "run_evaluation",
        "propose_recipe",
    ]
    result = tools[1].invoke(
        {
            "instructions": "Use the policy wording.",
            "model": "model-a",
            "reasoning_effort": "high",
            "reason": "The model should reason more.",
        }
    )
    assert "not allowed" in result
    assert backend.saved == []


def test_improver_approved_configuration_tool_saves_only_after_tool_approval():
    backend = StubBackend()
    tool = improver._tools(backend, "round-1")[1]
    result = tool.invoke(
        {
            "instructions": "Use the policy wording.",
            "model": "model-a",
            "reasoning_effort": "low",
            "reason": "This rule resolves the observed coverage errors.",
        }
    )
    assert "version 2" in result
    assert backend.saved[0]["model"] == "model-a"
    assert backend.saved[1]["tried_version"] == 2


def test_verdict_averages_measures_and_keeps_only_noise_beating_change(monkeypatch):
    backend = StubBackend()
    monkeypatch.setattr(improver, "ImproverBackend", lambda _round_id: backend)
    result = improver._verdict(
        backend.record,
        {
            "evaluation": {"decision_accuracy": 0.8},
            "held_out": [
                {
                    "decision_accuracy": 0.85,
                    "grade": 2.0,
                    "model_cost_per_claim": 0.018,
                    "time_per_claim": 1.8,
                },
                {
                    "decision_accuracy": 0.85,
                    "grade": 2.0,
                    "model_cost_per_claim": 0.018,
                    "time_per_claim": 1.8,
                },
            ],
        },
    )
    assert result["kept"] is True
    assert result["held_out_before"]["accuracy"] == 0.7
    assert result["held_out_after"]["grade"] == 2.0


def test_verdict_rolls_back_missing_grade(monkeypatch):
    backend = StubBackend()
    monkeypatch.setattr(improver, "ImproverBackend", lambda _round_id: backend)
    no_grade = {"decision_accuracy": 0.9, "grade": None}
    result = improver._verdict(
        backend.record,
        {"evaluation": {}, "held_out": [no_grade, no_grade]},
    )
    assert result["kept"] is False


def test_verdict_checks_objective_floors_noise_and_tolerances(monkeypatch):
    backend = StubBackend()
    monkeypatch.setattr(improver, "ImproverBackend", lambda _round_id: backend)

    def verdict(accuracy: float, grade: float, cost: float, seconds: float) -> bool:
        candidate = {
            "decision_accuracy": accuracy,
            "grade": grade,
            "model_cost_per_claim": cost,
            "time_per_claim": seconds,
        }
        result = improver._verdict(
            backend.record,
            {"evaluation": {}, "held_out": [candidate, candidate]},
        )
        return result["kept"]

    assert verdict(0.7, 1.7, 0.024, 2.4) is True
    assert verdict(0.64, 2.0, 0.02, 2.0) is False
    assert verdict(0.7, 1.6, 0.02, 2.0) is False
    assert verdict(0.7, 1.7, 0.02, 2.6) is False

    baseline = backend.baseline
    degraded = {
        "decision_accuracy": baseline["decision_accuracy"] - 0.11,
        "grade": baseline["grade"],
        "model_cost_per_claim": baseline["model_cost_per_claim"],
        "time_per_claim": baseline["time_per_claim"],
    }
    result = improver._verdict(
        backend.record,
        {"evaluation": {}, "held_out": [degraded, degraded]},
    )
    assert result["kept"] is False


def test_candidate_evaluation_refuses_when_estimate_exceeds_round_budget():
    backend = StubBackend()
    result = improver._evaluate_candidate(backend, "round-1")
    assert "refused" in result.lower()
    assert backend.estimates == [("queue", 2, 1), ("held_out", 2, 2)]
    assert backend.verdicts[0]["kept"] is False


def test_round_evaluations_use_test_version_and_stop_on_budget(monkeypatch):
    backend = StubBackend()
    calls = []

    def run(_client, version, dataset, occurrence=0):
        calls.append((version, dataset))
        return {"status": "complete", "metrics": {"decision_accuracy": 0.8}}

    monkeypatch.setattr(improver, "_run_evaluation", run)
    result = improver._run_round_evaluations(backend, 2)
    assert calls == [(2, "queue"), (2, "held_out"), (2, "held_out")]
    assert result["stopped"] is False

    calls.clear()

    def stopped(_client, version, dataset, occurrence=0):
        calls.append((version, dataset))
        return {"status": "stopped", "metrics": {}}

    monkeypatch.setattr(improver, "_run_evaluation", stopped)
    result = improver._run_round_evaluations(backend, 2)
    assert result["stopped"] is True
    assert calls == [(2, "queue")]


def test_improver_checkpoint_and_usage_callback(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    checkpointer = improver.ImproverCheckpointer()
    assert checkpointer.get() is checkpointer.get()
    records = []

    class Client:
        def __init__(self, round_id):
            records.append(round_id)

        def record_model_usage(self, usage):
            records.append(usage)

    monkeypatch.setattr(improver, "ImproverBackend", Client)
    callback = improver.ImproverUsageCallback("round-9", "model-a")
    callback.on_llm_end(
        SimpleNamespace(
            generations=[
                [
                    SimpleNamespace(
                        message=AIMessage(
                            content="done",
                            response_metadata={
                                "token_usage": {
                                    "prompt_tokens": 10,
                                    "completion_tokens": 4,
                                    "cost": 0.02,
                                }
                            },
                        )
                    )
                ]
            ],
            llm_output=None,
        )
    )
    assert records[0] == "round-9"
    assert records[1]["run_id"] == "round-9"
    assert records[1]["cost"] == 0.02


def test_agent_builder_uses_recipe_human_review_and_bounded_model(monkeypatch):
    backend = StubBackend()
    captured = {}
    monkeypatch.setattr(improver, "ImproverBackend", lambda _round_id: backend)
    monkeypatch.setattr(improver.CHECKPOINTER, "get", object)
    monkeypatch.setattr(
        improver, "create_agent", lambda **kwargs: captured.update(kwargs)
    )

    improver._agent("round-1", GenericFakeChatModel(messages=iter([])))
    prompt = captured["system_prompt"]
    assert prompt.endswith("Read results, then propose a change.")
    for tool_name in (
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    ):
        assert tool_name in prompt
    assert [tool.name for tool in captured["tools"]] == [
        "read_results",
        "propose_change",
        "run_evaluation",
        "propose_recipe",
    ]
    assert len(captured["middleware"]) == 2


def test_langfuse_callbacks_are_optional_and_use_round_session(monkeypatch):
    for name in (
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    callbacks, metadata = improver._callbacks("round-12")
    assert callbacks == []
    assert metadata["langfuse_session_name"] == "UnderCover Improvement round-12"
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "stub")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "stub")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://langfuse.test")
    monkeypatch.setattr(improver, "CallbackHandler", lambda: "callback")
    callbacks, _ = improver._callbacks("round-12")
    assert callbacks == ["callback"]


def test_interrupt_and_invoke_persist_pending_proposal_and_completion(monkeypatch):
    backend = StubBackend()
    backend.record["thread_id"] = "thread-12"
    monkeypatch.setattr(improver, "ImproverBackend", lambda _round_id: backend)

    class FakeGraph:
        def __init__(self, result):
            self.result = result
            self.calls = []

        def get_state(self, _config):
            return SimpleNamespace(next=())

        def invoke(self, state, config, durability):
            self.calls.append((state, config, durability))
            return self.result

    interrupt = SimpleNamespace(
        value={
            "action_requests": [
                {
                    "name": "propose_change",
                    "args": {"instructions": "A safe rule."},
                }
            ]
        }
    )
    pending = FakeGraph({"__interrupt__": [interrupt]})
    monkeypatch.setattr(improver, "_agent", lambda _round_id: pending)
    result = improver._invoke("round-1")
    assert result["__interrupt__"]
    assert backend.saved[-1]["status"] == "awaiting_approval"
    assert backend.saved[-1]["proposal"]["instructions"] == "A safe rule."

    complete = FakeGraph({"messages": []})
    monkeypatch.setattr(improver, "_agent", lambda _round_id: complete)
    improver._invoke("round-1", {"decision": "reject", "reason": "Try again."})
    assert isinstance(complete.calls[0][0], improver.Command)
    assert complete.calls[0][1]["configurable"]["thread_id"] == "thread-12"
    assert backend.saved[-1] == {"status": "complete", "stage": "complete"}


def test_evaluation_uses_fresh_context_and_round_tags(monkeypatch):
    backend = StubBackend()
    backend.record["settings"]["evaluation_concurrency"] = 4
    calls = []
    marker = contextvars.ContextVar("round_test_marker", default="fresh")
    marker.set("caller")

    def dispatch(*args):
        calls.append((args, marker.get()))

    monkeypatch.setattr(improver.dispatcher, "dispatch", dispatch)
    result = improver._run_evaluation(backend, 2, "held_out")
    assert calls[0][1] == "fresh"
    assert calls[0][0] == ("held_out-run", 4, ["copy-1"], True, "round-1")
    assert result["status"] == "complete"


def test_baseline_evaluations_run_once_and_stop_when_unaffordable(monkeypatch):
    backend = StubBackend()
    backend.record["thread_id"] = "thread-1"
    backend.record["evaluation_runs"] = []
    backend.record["settings"]["round_spend_limit"] = 2
    calls = []

    def run(_client, version, dataset):
        calls.append((version, dataset))
        backend.record["evaluation_runs"].append(
            {"version": version, "dataset": dataset, "run_id": str(len(calls))}
        )
        return {"status": "complete", "metrics": {}}

    monkeypatch.setattr(improver, "_run_evaluation", run)
    backend.held_out_scores = []
    backend.estimated_cost = {"queue": 0.1, "held_out": 0.1}
    backend.budget_left = 2
    improver._ensure_baselines(backend)
    assert calls == [(1, "queue"), (1, "held_out"), (1, "held_out")]

    calls.clear()
    backend.record["evaluation_runs"] = []
    backend.estimated_cost = {"queue": 1.0, "held_out": 1.0}
    backend.budget_left = 0.2
    improver._ensure_baselines(backend)
    assert calls == []
    assert backend.saved[-1]["status"] == "stopped"


def test_round_entry_and_resume_preserve_stop_state(monkeypatch):
    backend = StubBackend()
    monkeypatch.setattr(improver, "ImproverBackend", lambda _round_id: backend)
    baseline_calls = []
    monkeypatch.setattr(
        improver,
        "_ensure_baselines",
        lambda _client: baseline_calls.append("baseline"),
    )
    monkeypatch.setattr(improver, "_invoke", lambda _round_id, resume=None: {})
    improver.run_round("round-1")
    assert baseline_calls == ["baseline"]

    backend.record["stop_requested"] = True
    improver.resume_round("round-1", "reject", "Stop now")
    assert backend.saved[-1] == {"status": "stopped"}

    backend.record["stop_requested"] = False
    improver.resume_round("round-1", "approve", "Proceed")
    assert backend.saved[-1]["review_handler"] is None
