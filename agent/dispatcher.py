"""No-model dispatcher for independent durable claim workers."""

import operator
import os
import uuid
from typing import Annotated, TypedDict

import httpx
from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, Send

from agent import main as agent
from agent.connection import backend_client

BACKEND_URL = os.getenv(
    "UNDERCOVER_API", os.getenv("UNDERCOVER_BACKEND", "http://localhost:8000")
)


class DispatchState(TypedDict, total=False):
    """Claims and worker results for one dispatch graph invocation."""

    run_id: str
    claims: list[dict]
    results: Annotated[list[str], operator.add]
    claim_ids: list[str]
    evaluation: bool
    round_id: str


def backend() -> httpx.Client:
    """Return a client for backend dispatch operations."""
    return backend_client(BACKEND_URL, timeout=180)


def list_claims(state: DispatchState) -> dict:
    """Select eligible claims oldest submitted first."""
    with backend() as client:
        run_id = state.get("run_id", "")
        path = (
            f"/api/evaluations/{run_id}/claims"
            if state.get("evaluation")
            else "/api/claims"
        )
        claims = client.get(path).json()
    eligible = [
        claim
        for claim in claims
        if claim["status"] in ("waiting", "sent_back", "in_progress")
    ]
    with agent.ACTIVE_CLAIMS_LOCK:
        active_claims = agent.ACTIVE_CLAIMS.copy()
    eligible = [claim for claim in eligible if claim["claim_id"] not in active_claims]
    if state.get("claim_ids"):
        allowed = set(state.get("claim_ids", []))
        eligible = [claim for claim in eligible if claim["claim_id"] in allowed]
    return {"claims": sorted(eligible, key=lambda claim: claim["submitted_on"])}


def fan_out(state: DispatchState) -> list[Send]:
    """Send one independent task to the worker node for each claim."""
    return [
        Send(
            "work_claim",
            {
                "run_id": state.get("run_id", ""),
                "claims": [claim],
                "evaluation": state.get("evaluation", False),
                "round_id": state.get("round_id", ""),
            },
        )
        for claim in state.get("claims", [])
    ]


def _mark(run_id: str, claim_id: str, status: str) -> None:
    with backend() as client:
        client.post(
            f"/api/runs/{run_id}/items/{claim_id}", json={"status": status}
        ).raise_for_status()


def work_one(state: DispatchState) -> dict:
    """Reserve round budget before starting a claim, then release it on completion."""
    round_id = state.get("round_id", "")
    claim = state.get("claims", [{}])[0]
    if not round_id:
        return _work_one(state)
    run_id = state.get("run_id", "")
    claim_id = claim["claim_id"]
    with backend() as client:
        run = client.get(f"/api/runs/{run_id}").json()
        budget = client.post(
            f"/api/improvements/{round_id}/claim-budget",
            json={
                "action": "reserve",
                "run_id": run_id,
                "claim_id": claim_id,
                "configuration_version": run["configuration_version"],
            },
        )
        budget.raise_for_status()
        if not budget.json()["allowed"]:
            _mark(run_id, claim_id, "stopped")
            return {"results": [claim_id]}
    try:
        return _work_one(state)
    finally:
        with backend() as client:
            client.post(
                f"/api/improvements/{round_id}/claim-budget",
                json={
                    "action": "release",
                    "run_id": run_id,
                    "claim_id": claim_id,
                    "configuration_version": run["configuration_version"],
                },
            ).raise_for_status()


def _work_one(state: DispatchState) -> dict:
    """Work one claim while isolating errors from other workers."""
    claim = state.get("claims", [{}])[0]
    claim_id = claim["claim_id"]
    run_id = state.get("run_id", "")
    with agent.ACTIVE_CLAIMS_LOCK:
        if claim_id in agent.ACTIVE_CLAIMS:
            _mark(run_id, claim_id, "in_progress")
            return {"results": [claim_id]}
    prepared = _prepare_claim(claim_id, run_id)
    if prepared is None:
        _mark(run_id, claim_id, "handler")
        return {"results": [claim_id]}
    current, configuration = prepared
    _mark(run_id, claim_id, "in_progress")
    status = _run_claim_attempts(
        claim_id,
        current,
        configuration,
        state,
    )
    _mark(run_id, claim_id, status)
    return {"results": [claim_id]}


def _prepare_claim(claim_id: str, run_id: str) -> tuple[dict, dict] | None:
    """Start an eligible claim and resolve its durable configuration."""
    with backend() as client:
        current = client.get(f"/api/claims/{claim_id}").json()
        run_configuration = (
            client.get(f"/api/runs/{run_id}").json().get("configuration", {})
        )
        if current["status"] == "waiting_for_signoff":
            return None
        if current["status"] in ("waiting", "sent_back"):
            client.post(f"/api/claims/{claim_id}/start").raise_for_status()
            if current["status"] == "waiting":
                client.post(
                    f"/api/claims/{claim_id}/configuration",
                    json={"configuration": run_configuration},
                ).raise_for_status()
            current = client.get(f"/api/claims/{claim_id}").json()
        elif not current.get("configuration"):
            client.post(
                f"/api/claims/{claim_id}/configuration",
                json={"configuration": run_configuration},
            ).raise_for_status()
            current = client.get(f"/api/claims/{claim_id}").json()
        configuration = current.get("configuration") or run_configuration

    return current, configuration


def _run_claim_attempts(
    claim_id: str,
    current: dict,
    configuration: dict,
    state: DispatchState,
) -> str:
    """Run a claim twice at most, keeping recoverable failures visible."""
    run_id = state.get("run_id", "")
    evaluation = state.get("evaluation", False)
    round_id = state.get("round_id") or None
    status = "in_progress"
    for attempt in range(2):
        try:
            agent.work_claim(
                claim_id,
                agent.model(configuration),
                current.get("thread_id", claim_id),
                context={
                    "run_id": run_id,
                    "evaluation": evaluation,
                    "configuration": configuration,
                    "round_id": round_id,
                },
            )
            with backend() as client:
                current = client.get(f"/api/claims/{claim_id}").json()
            status = (
                "done"
                if evaluation
                else (
                    "handler"
                    if current["status"] == "waiting_for_signoff"
                    else ("done" if current.get("decision") else "in_progress")
                )
            )
            break
        except Exception as error:
            if isinstance(error, (ModelRateLimitError, ModelTimeoutError)):
                raise
            with backend() as client:
                current = client.get(f"/api/claims/{claim_id}").json()
                if current.get("decision"):
                    status = "done"
                    break
                client.post(
                    f"/api/claims/{claim_id}/retry", json={"attempt": attempt + 1}
                ).raise_for_status()
                current = client.get(f"/api/claims/{claim_id}").json()
                if attempt == 1:
                    status = "handler"
    return status


def _graph():
    """Compile the lab-style list, fan-out and worker graph."""

    def retry_exhausted(state: DispatchState) -> dict:
        """Keep an exhausted transient failure in progress for a later dispatch."""
        claim = state.get("claims", [{}])[0]
        _mark(state.get("run_id", ""), claim["claim_id"], "in_progress")
        return {"results": [claim["claim_id"]]}

    graph = StateGraph(DispatchState)
    graph.add_node("list_claims", list_claims)
    graph.add_node(
        "work_claim",
        work_one,
        retry_policy=RetryPolicy(
            max_attempts=3,
            initial_interval=2,
            backoff_factor=2,
            retry_on=(ModelRateLimitError, ModelTimeoutError),
        ),
        error_handler=retry_exhausted,
    )
    graph.add_edge(START, "list_claims")
    graph.add_conditional_edges("list_claims", fan_out, ["work_claim"])
    graph.add_edge("work_claim", END)
    return graph.compile()


def dispatch(
    run_id: str,
    concurrency: int,
    claim_ids: list[str] | None = None,
    evaluation: bool = False,
    round_id: str | None = None,
) -> dict:
    """Run all waiting and in-progress claims with bounded parallel workers."""
    state: DispatchState = {"run_id": run_id, "results": [], "evaluation": evaluation}
    if round_id:
        state["round_id"] = round_id
    if claim_ids:
        state["claim_ids"] = claim_ids
    result = _graph().invoke(state, config={"max_concurrency": concurrency})
    with backend() as client:
        run = client.get(f"/api/runs/{run_id}").json()
        statuses: dict[str, int] = {}
        claims_path = (
            f"/api/evaluations/{run_id}/claims" if evaluation else "/api/claims"
        )
        claims = {claim["claim_id"]: claim for claim in client.get(claims_path).json()}
        for item in run["items"]:
            claim = claims.get(item["claim_id"], {})
            decision = claim.get("decision") or {}
            status = decision.get("decision", "in progress")
            if claim.get("status") == "waiting_for_signoff":
                status = "waiting for sign-off"
            elif item["status"] == "handler":
                status = "handler"
            elif item["status"] == "stopped":
                status = "stopped"
            statuses[status] = statuses.get(status, 0) + 1
        summary = ", ".join(
            f"{count} {status}" for status, count in sorted(statuses.items())
        )
        client.post(
            f"/api/runs/{run_id}/complete",
            json={"message": summary or "No claims to work."},
        ).raise_for_status()
        if evaluation:
            client.post(f"/api/evaluations/{run_id}/clear").raise_for_status()
        return {"run_id": run_id, "worked": result.get("results", [])}


def new_run(concurrency: int) -> str:
    """Create a run record for all eligible queue claims."""
    with backend() as client:
        claims = client.get("/api/claims").json()
        eligible = [
            claim
            for claim in claims
            if claim["status"] in ("waiting", "sent_back", "in_progress")
        ]
        run = client.post(
            "/api/runs",
            json={
                "items": [
                    {"claim_id": claim["claim_id"], "description": "Review claim"}
                    for claim in eligible
                ],
                "run_id": str(uuid.uuid4()),
                "concurrency": concurrency,
            },
        )
        run.raise_for_status()
        return run.json()["run_id"]
