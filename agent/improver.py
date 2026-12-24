"""Durable, human-reviewed agent configuration improvement rounds."""

import contextvars
import json
import os
from time import monotonic
from typing import Any, Protocol

from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
)
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, tool
from langchain_openai import ChatOpenAI
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from agent import dispatcher
from agent.improver_api import ImproverBackend

OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
DEFAULT_MODEL = "openai/gpt-6-luna"
MAX_MODEL_CALLS = 30
HELD_OUT_BASELINE_RUNS = 2


class ImproverCheckpointer:
    """Share a bounded Postgres pool while isolating each round thread."""

    def __init__(self) -> None:
        self.pool: Any = None
        self.url = ""
        self.memory = InMemorySaver()

    def open(self) -> None:
        """Open and initialize the durable improvement checkpoint pool."""
        database_url = os.getenv("DATABASE_URL", "")
        if not database_url or (self.pool is not None and self.url == database_url):
            return
        self.pool = ConnectionPool(
            database_url,
            min_size=1,
            max_size=4,
            kwargs={
                "autocommit": True,
                "prepare_threshold": None,
                "row_factory": dict_row,
                "options": "-c search_path=undercover",
            },
            open=True,
        )
        PostgresSaver(self.pool).setup()
        self.url = database_url

    def get(self):
        """Return this process's Postgres or test checkpointer."""
        database_url = os.getenv("DATABASE_URL", "")
        if not database_url:
            return self.memory
        self.open()
        return PostgresSaver(self.pool)


CHECKPOINTER = ImproverCheckpointer()


class ImproverUsageCallback(BaseCallbackHandler):
    """Record model token use and cost against its round."""

    def __init__(self, round_id: str, model_name: str) -> None:
        self.round_id = round_id
        self.model_name = model_name
        self.started = monotonic()

    def on_llm_start(self, serialized, prompts, **kwargs) -> None:
        """Start measuring the active model call."""
        self.started = monotonic()

    def on_llm_end(self, response, **kwargs) -> None:
        """Persist provider token usage after each improver reply."""
        message = response.generations[0][0].message
        usage = dict(getattr(message, "response_metadata", {}).get("token_usage", {}))
        usage.update(getattr(message, "usage_metadata", {}) or {})
        if not usage and response.llm_output:
            usage = dict(response.llm_output.get("token_usage", {}))
        ImproverBackend(self.round_id).record_model_usage(
            {
                "claim_id": f"IMPROVER-{self.round_id}",
                "run_id": self.round_id,
                "model": self.model_name,
                "input_tokens": usage.get(
                    "prompt_tokens", usage.get("input_tokens", 0)
                ),
                "output_tokens": usage.get(
                    "completion_tokens", usage.get("output_tokens", 0)
                ),
                "cost": usage.get("cost", 0),
                "seconds": max(0, monotonic() - self.started),
            }
        )


class ImproverClient(Protocol):
    """Interface used by the improver tools and round orchestration."""

    round_id: str

    def get_round(self) -> dict: ...

    def current_recipe(self) -> dict: ...

    def estimate_evaluations(
        self, dataset: str, configuration_version: int, count: int = 1
    ) -> dict: ...

    def read_results(self) -> dict: ...

    def save_state(self, update: dict) -> dict: ...

    def propose_configuration(self, proposal: dict) -> dict: ...

    def propose_recipe(self, proposal: dict) -> dict: ...

    def start_evaluation(self, dataset: str, configuration_version: int) -> dict: ...

    def get_evaluation(self, evaluation_id: str) -> dict: ...

    def get_run(self, run_id: str) -> dict: ...

    def complete_run(self, run_id: str, message: str) -> dict: ...

    def clear_evaluation(self, evaluation_id: str) -> dict: ...

    def save_verdict(self, verdict: dict) -> dict: ...


def _instruction(recipe: str) -> str:
    """Wrap the versioned recipe with the claim agent's working context."""
    return (
        "You improve the configuration of UnderCover's claim agent, which decides "
        "travel insurance claims.\n"
        "The claim agent works from its instructions, policy wording, claims manual, "
        "the claim, the policy, and the customer's earlier claims. It can search for "
        "and read policy and manual sections and calculate a payout. Its context "
        "tools are lookup_term, describe_fields, get_plan, get_claim_rules, "
        "search_reference_data, search_documents and read_section. Customer memory "
        "is available only on non-evaluation runs, while app claim history remains "
        "authoritative for repeat-claim rules. Changes to its "
        "instructions must state general rules and must never name a claim.\n"
        "Follow your recipe one step at a time and use the tools "
        "when the recipe asks.\n\n"
        f"# Your recipe\n\n{recipe}"
    )


def _evaluate_candidate(client: ImproverClient, round_id: str) -> str:
    """Evaluate an approved version and persist its objective verdict."""
    record = client.get_round()
    version = record.get("tried_version")
    if version is None:
        return (
            "There is no approved new configuration to evaluate. "
            "Propose a change first."
        )
    existing = [
        item
        for item in record.get("evaluation_runs", [])
        if item.get("version") == version
    ]
    completed = {"queue": 0, "held_out": 0}
    for item in existing:
        if client.get_run(item["run_id"]).get("status") == "complete":
            completed[item["dataset"]] = completed.get(item["dataset"], 0) + 1
    if completed["queue"] >= 1 and completed["held_out"] >= HELD_OUT_BASELINE_RUNS:
        return (
            "This version has already been tested. Review its saved verdict "
            "and propose the recipe."
        )
    if not existing:
        estimates = [
            client.estimate_evaluations("queue", version),
            client.estimate_evaluations("held_out", version, HELD_OUT_BASELINE_RUNS),
        ]
        estimate = sum(item["estimated_cost"] for item in estimates)
        budget_left = estimates[0]["budget_left"]
        if estimate > budget_left:
            verdict = {
                "version": version,
                "kept": False,
                "reason": (
                    f"Evaluation refused: estimated cost is ${estimate:.2f}; "
                    f"the round budget has ${budget_left:.2f} remaining."
                ),
                "held_out_before": None,
                "held_out_after": None,
                "evaluation_after": None,
                "held_out_runs": [],
                "recipe_version": record["recipe_version"],
            }
            client.save_verdict(verdict)
            return json.dumps(verdict, indent=2)
    evaluation = _run_round_evaluations(client, version)
    if evaluation.get("stopped"):
        verdict = {
            "version": version,
            "kept": False,
            "reason": ("The trial stopped when its remaining spend limit was reached."),
            "held_out_before": None,
            "held_out_after": None,
            "evaluation_after": evaluation.get("evaluation", {}).get("metrics"),
            "held_out_runs": evaluation.get("held_out", []),
            "recipe_version": record["recipe_version"],
        }
    else:
        verdict = _verdict(record, evaluation)
    client.save_verdict(verdict)
    return json.dumps(verdict, indent=2)


def _tools(client: ImproverClient, round_id: str) -> list[BaseTool]:
    """Build the four improvement tools over the isolated backend client."""

    @tool
    def read_results() -> str:
        """Read scores, examples, objectives, budget and allowed models."""
        return json.dumps(client.read_results(), indent=2)

    @tool
    def propose_change(
        instructions: str, model: str, reasoning_effort: str, reason: str
    ) -> str:
        """Propose a complete claim-agent configuration for handler review."""
        result = client.read_results()
        if reasoning_effort not in result["models_allowed"].get(model, {}).get(
            "reasoning_efforts", []
        ):
            return (
                f"{model} at {reasoning_effort} is not allowed. Choose an allowed "
                "model and reasoning effort."
            )
        if not instructions.strip() or not reason.strip():
            return "Instructions and a reason are required. Send a complete proposal."
        proposal = {
            "instructions": instructions,
            "model": model,
            "reasoning_effort": reasoning_effort,
            "reason": reason,
        }
        saved = client.propose_configuration(proposal)
        client.save_state(
            {
                "status": "working",
                "stage": "proposal_approved",
                "proposal": {**proposal, "type": "configuration"},
                "tried_version": saved["version"],
            }
        )
        return (
            f"Handler approved this as version {saved['version']}. "
            "Run the evaluation next."
        )

    @tool
    def run_evaluation() -> str:
        """Evaluate the newest approved version, then apply the held-out keep rule."""
        return _evaluate_candidate(client, round_id)

    @tool
    def propose_recipe(recipe: str, reason: str) -> str:
        """Propose a new version of the improver recipe for handler review."""
        if not recipe.strip() or not reason.strip():
            return (
                "A complete recipe and reason are required. Send a complete proposal."
            )
        saved = client.propose_recipe({"recipe": recipe, "reason": reason})
        client.save_state(
            {
                "status": "working",
                "stage": "recipe_approved",
                "proposal": {"type": "recipe", "recipe": recipe, "reason": reason},
                "recipe_version_proposed": saved["version"],
            }
        )
        return f"Handler approved recipe version {saved['version']}."

    return [read_results, propose_change, run_evaluation, propose_recipe]


def _agent(round_id: str, model_override: BaseChatModel | None = None):
    """Create the tool-limited improver and its review middleware."""
    client = ImproverBackend(round_id)
    model_name = os.getenv("MODEL_NAME") or DEFAULT_MODEL
    llm = model_override or ChatOpenAI(
        model=model_name,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort="default" if os.getenv("MODEL_NAME") else "medium",
        timeout=300,
        max_retries=0,
        model_kwargs={"parallel_tool_calls": False},
    )
    recipe = client.current_recipe()["recipe"]
    middleware = HumanInTheLoopMiddleware(
        interrupt_on={
            "propose_change": {"allowed_decisions": ["approve", "reject"]},
            "propose_recipe": {"allowed_decisions": ["approve", "reject"]},
        }
    )
    middleware_steps: list[Any] = [
        ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS),
        middleware,
    ]
    return create_agent(
        model=llm,
        tools=_tools(client, round_id),
        system_prompt=_instruction(recipe),
        middleware=middleware_steps,
        checkpointer=CHECKPOINTER.get(),
    )


def _callbacks(round_id: str) -> tuple[list[BaseCallbackHandler], dict]:
    """Set up one round-named Langfuse session when tracing is configured."""
    callbacks: list[BaseCallbackHandler] = []
    metadata = {
        "langfuse_session_id": f"UnderCover Improvement {round_id}",
        "langfuse_session_name": f"UnderCover Improvement {round_id}",
        "langfuse_tags": [round_id],
    }
    if all(
        os.getenv(name)
        for name in ("LANGFUSE_SECRET_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_BASE_URL")
    ):
        callbacks.append(CallbackHandler())
    return callbacks, metadata


def _save_interrupt(round_id: str, result: dict) -> None:
    """Expose the pending human-review proposal in backend round state."""
    pending = result.get("__interrupt__", [])
    if not pending:
        return
    value = getattr(pending[0], "value", {})
    action = (value.get("action_requests") or [{}])[0]
    client = ImproverBackend(round_id)
    proposal = {
        "type": action.get("name", "configuration"),
        **action.get("args", {}),
    }
    status = (
        "awaiting_recipe_approval"
        if action.get("name") == "propose_recipe"
        else "awaiting_approval"
    )
    client.save_state({"status": status, "stage": "proposal", "proposal": proposal})


def _invoke(round_id: str, resume: dict | None = None) -> dict:
    """Invoke or resume the durable LangChain graph synchronously."""
    client = ImproverBackend(round_id)
    record = client.get_round()
    graph = _agent(round_id)
    callbacks, metadata = _callbacks(round_id)
    config: RunnableConfig = {
        "configurable": {"thread_id": record["thread_id"]},
        "callbacks": [
            *callbacks,
            ImproverUsageCallback(round_id, os.getenv("MODEL_NAME") or DEFAULT_MODEL),
        ],
        "metadata": metadata,
    }
    if resume:
        state: Any = Command(
            resume={
                "decisions": [{"type": resume["decision"], "message": resume["reason"]}]
            }
        )
    elif graph.get_state(config).next:
        state = None
    else:
        state = {"messages": [HumanMessage("Start the improvement round.")]}
    with propagate_attributes(
        session_id=f"UnderCover-Improvement-{round_id}",
        trace_name=f"UnderCover Improvement {round_id}",
        tags=[round_id],
    ):
        result = graph.invoke(state, config=config, durability="sync")
    _save_interrupt(round_id, result)
    if not result.get("__interrupt__"):
        current = client.get_round()
        if current.get("status") not in ("stopped", "stopping"):
            client.save_state({"status": "complete", "stage": "complete"})
    return result


def _run_evaluation(
    client: ImproverClient, version: int, dataset: str, occurrence: int = 0
) -> dict:
    """Run or resume one evaluation pinned to a configuration version."""
    round_record = client.get_round()
    matching_runs = [
        item
        for item in round_record.get("evaluation_runs", [])
        if item.get("dataset") == dataset and item.get("version") == version
    ]
    if occurrence < len(matching_runs):
        run = client.get_run(matching_runs[occurrence]["run_id"])
        pending_claim_ids = [
            item["claim_id"]
            for item in run.get("items", [])
            if item.get("status") not in ("done", "handler")
        ]
    else:
        run = client.start_evaluation(dataset, version)
        pending_claim_ids = run.get("claim_ids", [])
    if pending_claim_ids:
        contextvars.Context().run(
            dispatcher.dispatch,
            run["run_id"],
            round_record["settings"]["evaluation_concurrency"],
            pending_claim_ids,
            True,
            client.round_id,
        )
    elif run.get("status") == "in_progress":
        client.complete_run(
            run["run_id"], "Recovered evaluation with all claims already complete."
        )
        client.clear_evaluation(run["run_id"])
    return client.get_evaluation(run["run_id"])


def _run_round_evaluations(client: ImproverClient, version: int) -> dict:
    """Run one evaluation-set and two held-out evaluations for a candidate."""
    evaluation = _run_evaluation(client, version, "queue", occurrence=0)
    if evaluation["status"] == "stopped":
        return {"evaluation": evaluation, "held_out": [], "stopped": True}
    held_out = []
    for occurrence in range(HELD_OUT_BASELINE_RUNS):
        result = _run_evaluation(client, version, "held_out", occurrence=occurrence)
        held_out.append(result["metrics"])
        if result["status"] == "stopped":
            return {"evaluation": evaluation, "held_out": held_out, "stopped": True}
    return {"evaluation": evaluation, "held_out": held_out, "stopped": False}


def _average(scores: list[dict], metric: str) -> float | None:
    """Average a measure across the held-out baseline or candidate runs."""
    values = [score.get(metric) for score in scores]
    valid = [value for value in values if isinstance(value, (int, float))]
    return sum(valid) / len(valid) if valid and len(valid) == len(values) else None


def _verdict(round_record: dict, scores: dict) -> dict:
    """Apply frozen objective, noise and tolerance rules to candidate results."""
    client = ImproverBackend(round_record["round_id"])
    context = client.read_results()
    baseline = context["held_out_scores"][-2:]
    candidate = scores["held_out"]
    keys = {
        "accuracy": "decision_accuracy",
        "grade": "grade",
        "cost_per_claim": "model_cost_per_claim",
        "seconds_per_claim": "time_per_claim",
    }
    before = {name: _average(baseline, key) for name, key in keys.items()}
    after = {name: _average(candidate, key) for name, key in keys.items()}
    settings = round_record["settings"]
    has_grade = before["grade"] is not None and after["grade"] is not None
    objectives_met = (
        has_grade
        and after["accuracy"] is not None
        and after["grade"] is not None
        and after["accuracy"] >= settings["objectives"]["accuracy"]
        and after["grade"] >= settings["objectives"]["grade"]
    )
    improvements = []
    regressions = []
    for name in keys:
        old, new = before[name], after[name]
        if old is None or new is None:
            continue
        delta = (
            new - old if name in ("accuracy", "grade") else (new - old) / max(old, 1e-9)
        )
        improved = (
            delta > settings["noise"][name]
            if name in ("accuracy", "grade")
            else delta < -settings["noise"][name]
        )
        regressed = (
            delta < -settings["tolerance"][name]
            if name in ("accuracy", "grade")
            else delta > settings["tolerance"][name]
        )
        if improved:
            improvements.append(name)
        if regressed:
            regressions.append(name)
    kept = bool(objectives_met and improvements and not regressions)
    reason = (
        "The candidate meets both objectives, improves at least one measure beyond "
        "noise, and stays within every tolerance."
        if kept
        else "The candidate missed an objective, lacked a graded baseline, did not "
        "improve beyond noise, or exceeded a regression tolerance."
    )
    return {
        "version": round_record["tried_version"],
        "kept": kept,
        "reason": reason,
        "held_out_before": before,
        "held_out_after": after,
        "evaluation_after": scores["evaluation"],
        "held_out_runs": candidate,
        "recipe_version": round_record["recipe_version"],
    }


def _ensure_baselines(client: ImproverClient) -> None:
    """Create the initial evaluation-set and two held-out baseline runs if absent."""
    record = client.get_round()
    context = client.read_results()
    existing = [item for item in record.get("evaluation_runs", [])]
    queue_missing = not any(
        item.get("dataset") == "queue"
        and item.get("version") == record["configuration_version"]
        for item in existing
    )
    held = [
        item
        for item in existing
        if item.get("dataset") == "held_out"
        and item.get("version") == record["configuration_version"]
    ]
    held_missing = max(0, HELD_OUT_BASELINE_RUNS - len(held))
    estimate = 0.0
    left = record["settings"]["round_spend_limit"] - record.get("cost", 0)
    if queue_missing:
        queue_estimate = client.estimate_evaluations(
            "queue", record["configuration_version"]
        )
        estimate += queue_estimate["estimated_cost"]
        left = queue_estimate["budget_left"]
    if held_missing:
        held_estimate = client.estimate_evaluations(
            "held_out", record["configuration_version"], held_missing
        )
        estimate += held_estimate["estimated_cost"]
        left = held_estimate["budget_left"]
    if estimate > left:
        client.save_state(
            {
                "status": "stopped",
                "stage": "baseline",
                "stop_requested": True,
                "stop_reason": (
                    f"Baseline evaluations were refused: estimated ${estimate:.2f}, "
                    f"budget remaining ${left:.2f}."
                ),
            }
        )
        return
    if queue_missing:
        result = _run_evaluation(client, record["configuration_version"], "queue")
        if result["status"] == "stopped":
            client.save_state(
                {
                    "status": "stopped",
                    "stop_requested": True,
                    "stop_reason": "Baseline evaluation stopped at the spend limit.",
                }
            )
            return
    while len(held) < HELD_OUT_BASELINE_RUNS:
        if (
            not context.get("held_out_scores")
            or len(context["held_out_scores"]) < HELD_OUT_BASELINE_RUNS
        ):
            result = _run_evaluation(
                client, record["configuration_version"], "held_out"
            )
            if result["status"] == "stopped":
                client.save_state(
                    {
                        "status": "stopped",
                        "stop_requested": True,
                        "stop_reason": (
                            "Baseline evaluation stopped at the spend limit."
                        ),
                    }
                )
                return
        else:
            break
        record = client.get_round()
        held = [
            item
            for item in record.get("evaluation_runs", [])
            if item.get("dataset") == "held_out"
            and item.get("version") == record["configuration_version"]
        ]


def run_round(round_id: str) -> None:
    """Prepare baselines and start the improver's first work stretch."""
    client = ImproverBackend(round_id)
    client.save_state({"status": "working", "stage": "baseline"})
    _ensure_baselines(client)
    if client.get_round().get("stop_requested"):
        return
    _invoke(round_id)


def resume_round(round_id: str, decision: str, reason: str) -> None:
    """Resume a durable approval or send a rejection reason back to the model."""
    client = ImproverBackend(round_id)
    record = client.get_round()
    if record.get("stop_requested"):
        client.save_state({"status": "stopped"})
        return
    client.save_state(
        {"status": "working", "review_handler": record.get("review_handler")}
    )
    result = _invoke(round_id, {"decision": decision, "reason": reason})
    if result.get("__interrupt__"):
        return
    record = client.get_round()
    if record.get("stop_requested"):
        client.save_state(
            {"status": "complete" if record.get("verdict_reached") else "stopped"}
        )
