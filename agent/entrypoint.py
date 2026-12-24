"""AgentCore Runtime entrypoint for UnderCover's claim agent."""

import asyncio
import logging
import os
import random
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Literal

import httpx
from bedrock_agentcore import BedrockAgentCoreApp
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.exceptions import HTTPException

from agent import dispatcher, improver
from agent import main as claim_agent
from agent.connection import backend_client
from agent.improver_api import ImproverBackend

logger = logging.getLogger(__name__)
app = BedrockAgentCoreApp()
BACKEND_URL = os.getenv(
    "UNDERCOVER_API", os.getenv("UNDERCOVER_BACKEND", "http://127.0.0.1:8000")
)
RUN_LOCK = threading.Lock()
RUN_ACTIVE = {"value": False}
RUN_KIND = {"value": ""}
INITIALIZATION_LOCK = threading.Lock()
INITIALIZATION = {"ready": False}


class Payload(BaseModel):
    """Base for strict operation payloads."""

    model_config = ConfigDict(extra="forbid")


class StartDispatch(Payload):
    agents: int = Field(ge=1, le=25)


class StartEvaluation(Payload):
    dataset: Literal["queue", "held_out"]
    size: Literal["whole", "tiny"]
    concurrency: int = Field(ge=1, le=25)


class ClaimRequest(Payload):
    claim_id: str = Field(min_length=1)


class ImprovementStart(Payload):
    round_id: str = Field(min_length=1)


class ImprovementResume(Payload):
    round_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=1, max_length=2000)
    handler: str = Field(min_length=1)


class ImprovementStop(Payload):
    round_id: str = Field(min_length=1)


class WorkRefusal(Exception):
    """A durable work record cannot be accepted in its current state."""


OPERATIONS: dict[str, type[Payload]] = {
    "start_dispatch": StartDispatch,
    "start_evaluation": StartEvaluation,
    "run_claim_thread": ClaimRequest,
    "resume_claim": ClaimRequest,
    "start_improvement_round": ImprovementStart,
    "resume_improvement_round": ImprovementResume,
    "request_improvement_stop": ImprovementStop,
}


def is_runtime() -> bool:
    """Detect Runtime from the credential-provider settings supplied at deploy."""
    return any(
        name.startswith("AGENTCORE_CREDENTIAL_") and name.endswith("_NAME")
        for name in os.environ
    )


def load_runtime_credentials(
    identity_client_factory: Callable[[str], Any] | None = None,
    workload_token: str | None = None,
) -> None:
    """Fetch the configured API key and database credentials on first request."""
    if identity_client_factory is None:
        from bedrock_agentcore.services.identity import (  # noqa: PLC0415
            IdentityClient,
        )

        identity_client_factory = IdentityClient
    if workload_token is None:
        from bedrock_agentcore.runtime.context import (  # noqa: PLC0415
            BedrockAgentCoreContext,
        )

        workload_token = BedrockAgentCoreContext.get_workload_access_token()
    identity_token = workload_token
    if not identity_token:
        raise RuntimeError("AgentCore Runtime did not provide workload identity")
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION", "us-west-2")
    identity = identity_client_factory(region)
    for name in ("OPENROUTER_API_KEY", "UNDERCOVER_API_KEY", "DATABASE_URL"):
        provider = os.getenv(f"AGENTCORE_CREDENTIAL_{name}_NAME")
        if not provider:
            raise RuntimeError(
                f"AgentCore Identity provider for {name} is not configured"
            )
        os.environ[name] = asyncio.run(
            identity.get_api_key(
                provider_name=provider,
                agent_identity_token=identity_token,
            )
        )


def open_checkpoints() -> None:
    """Initialize both durable graph pools before the first request is accepted."""
    claim_agent.CHECKPOINTERS.open()
    improver.CHECKPOINTER.open()


def stop_interrupted_work() -> None:
    """Recover work the previous agent process left active."""
    try:
        with backend_client(BACKEND_URL, timeout=5) as client:
            client.post("/api/runs/stop-active").raise_for_status()
            client.post("/api/improvements/stop-interrupted").raise_for_status()
    except httpx.HTTPError:
        logger.warning("Could not recover interrupted work", exc_info=True)


def ensure_ready() -> None:
    """Initialize credentials and resources once, retrying after any failure."""
    if INITIALIZATION["ready"]:
        return
    with INITIALIZATION_LOCK:
        if INITIALIZATION["ready"]:
            return
        if is_runtime():
            random.seed()
            load_runtime_credentials()
        if not os.getenv("UNDERCOVER_API_KEY"):
            raise RuntimeError("UNDERCOVER_API_KEY is missing")
        open_checkpoints()
        stop_interrupted_work()
        INITIALIZATION["ready"] = True


def authorized(context: Any) -> bool:
    """Require a bearer key for local calls while Runtime uses IAM invocation."""
    if is_runtime():
        return True
    request = getattr(context, "request", None)
    headers = getattr(request, "headers", {})
    authorization = headers.get("authorization", "")
    expected = os.getenv("UNDERCOVER_API_KEY", "")
    return bool(expected and authorization == f"Bearer {expected}")


def invoke_operation(payload: Any, context: Any = None) -> dict:
    """Validate and accept one operation, or answer with a clear refusal."""
    if not isinstance(payload, dict):
        raise HTTPException(HTTPStatus.BAD_REQUEST, "The request must be a JSON object")
    operation = payload.get("operation")
    if operation != "health" and not authorized(context):
        raise HTTPException(
            HTTPStatus.UNAUTHORIZED, "A valid bearer API key is required"
        )
    if operation != "health" and operation not in OPERATIONS:
        raise HTTPException(HTTPStatus.BAD_REQUEST, "Unknown agent operation")
    if operation == "health":
        if set(payload) != {"operation"}:
            raise HTTPException(HTTPStatus.BAD_REQUEST, "Health takes no inputs")
        ensure_ready()
        return {"healthy": True}
    schema = OPERATIONS[operation]
    try:
        request = schema.model_validate(
            {key: value for key, value in payload.items() if key != "operation"}
        )
    except ValidationError as error:
        raise HTTPException(HTTPStatus.BAD_REQUEST, str(error)) from error
    ensure_ready()
    handler = globals()[operation]
    return handler(request)


@app.entrypoint
def entrypoint(payload: dict, context: Any) -> dict:
    """Run AgentCore operations without blocking its health endpoint."""
    return invoke_operation(payload, context)


def _reserve_run(kind: str) -> str | None:
    with RUN_LOCK:
        if RUN_ACTIVE["value"]:
            return f"A {RUN_KIND['value']} is already running"
        RUN_ACTIVE.update(value=True)
        RUN_KIND.update(value=kind)
    return None


def _release_run() -> None:
    with RUN_LOCK:
        RUN_ACTIVE.update(value=False)
        RUN_KIND.update(value="")


def _start_task(name: str, work: Callable[[], None], run_kind: str = "") -> None:
    task_id = app.add_async_task(name)
    thread = threading.Thread(
        target=_run_task,
        args=(task_id, work, run_kind),
        daemon=True,
    )
    try:
        thread.start()
    except Exception:
        app.complete_async_task(task_id)
        if run_kind:
            _release_run()
        raise


def _run_task(task_id: int, work: Callable[[], None], run_kind: str) -> None:
    try:
        work()
    except Exception:
        logger.exception("Background agent work failed")
    finally:
        if run_kind:
            _release_run()
        app.complete_async_task(task_id)


def _schedule_exclusive(
    kind: str,
    operation: str,
    prepare: Callable[[], tuple[dict, Callable[[], None]]],
) -> dict:
    refusal = _reserve_run(kind)
    if refusal:
        return {"refused": refusal}
    try:
        result, work = prepare()
        _start_task(operation, work, kind)
    except httpx.HTTPStatusError as error:
        _release_run()
        if error.response.status_code == HTTPStatus.CONFLICT:
            return {"refused": error.response.json().get("detail", "Work was refused")}
        raise
    except WorkRefusal as error:
        _release_run()
        return {"refused": str(error)}
    except Exception:
        _release_run()
        raise
    return {"accepted": True, **result}


def start_dispatch(request: StartDispatch) -> dict:
    """Create a queue run and hand it to a background worker."""

    def prepare() -> tuple[dict, Callable[[], None]]:
        run_id = dispatcher.new_run(request.agents)

        def work() -> None:
            dispatcher.dispatch(run_id, request.agents)

        return {"run_id": run_id, "status": "in_progress"}, work

    return _schedule_exclusive("dispatch", "dispatch", prepare)


def start_evaluation(request: StartEvaluation) -> dict:
    """Create evaluation copies and hand them to a background worker."""

    def prepare() -> tuple[dict, Callable[[], None]]:
        with backend_client(BACKEND_URL, timeout=60) as client:
            response = client.post("/api/evaluations/create", json=request.model_dump())
            response.raise_for_status()
            run = response.json()

        def work() -> None:
            dispatcher.dispatch(
                run["run_id"],
                request.concurrency,
                run["claim_ids"],
                evaluation=True,
            )

        return (
            {"run_id": run["run_id"], "status": "in_progress"},
            work,
        )

    return _schedule_exclusive("evaluation", "evaluation", prepare)


def _claim_details(claim_id: str) -> dict:
    with backend_client(BACKEND_URL, timeout=10) as client:
        response = client.get(f"/api/claims/{claim_id}")
        response.raise_for_status()
        return response.json()


def _work_claim(claim_id: str, resume_only: bool) -> None:
    try:
        claim = _claim_details(claim_id)
        configuration = claim.get("configuration")
        context: claim_agent.WorkContext = {"configuration": configuration or {}}
        claim_agent.work_claim(
            claim_id,
            claim_agent.model(configuration),
            claim.get("thread_id", claim_id),
            context=context,
            resume_only=resume_only,
        )
    finally:
        with claim_agent.ACTIVE_CLAIMS_LOCK:
            claim_agent.ACTIVE_CLAIMS.discard(claim_id)


def _reserve_claim(claim_id: str) -> bool:
    with claim_agent.ACTIVE_CLAIMS_LOCK:
        if claim_id in claim_agent.ACTIVE_CLAIMS:
            return False
        claim_agent.ACTIVE_CLAIMS.add(claim_id)
    return True


def run_claim_thread(request: ClaimRequest) -> dict:
    """Accept a fresh claim thread as AgentCore-managed background work."""
    if not _reserve_claim(request.claim_id):
        return {"refused": "Claim is already being worked"}
    try:
        _start_task(
            f"claim:{request.claim_id}",
            lambda: _work_claim(request.claim_id, False),
        )
    except Exception:
        with claim_agent.ACTIVE_CLAIMS_LOCK:
            claim_agent.ACTIVE_CLAIMS.discard(request.claim_id)
        raise
    return {"accepted": True}


def resume_claim(request: ClaimRequest) -> dict:
    """Accept a paused claim and resume it outside any dispatch or evaluation."""
    try:
        claim = _claim_details(request.claim_id)
    except httpx.HTTPStatusError as error:
        return {"refused": error.response.json().get("detail", "Claim not found")}
    except httpx.HTTPError:
        raise
    thread_id = claim.get("thread_id", request.claim_id)
    configuration = claim.get("configuration")
    if not claim_agent.claim_is_paused(thread_id, configuration):
        return {"refused": "Claim is not paused for a handler response"}
    if not _reserve_claim(request.claim_id):
        return {"refused": "Claim is already being worked"}
    try:
        if claim.get("status") == "sent_back":
            with backend_client(BACKEND_URL, timeout=10) as client:
                response = client.post(f"/api/claims/{request.claim_id}/start")
                response.raise_for_status()
        elif claim.get("status") != "decided" or claim.get("paid_amount") is None:
            with claim_agent.ACTIVE_CLAIMS_LOCK:
                claim_agent.ACTIVE_CLAIMS.discard(request.claim_id)
            return {"refused": "Claim is not waiting for handler review"}
        _start_task(
            f"resume:{request.claim_id}",
            lambda: _work_claim(request.claim_id, True),
        )
    except httpx.HTTPStatusError as error:
        with claim_agent.ACTIVE_CLAIMS_LOCK:
            claim_agent.ACTIVE_CLAIMS.discard(request.claim_id)
        if error.response.status_code == HTTPStatus.CONFLICT:
            return {"refused": error.response.json().get("detail", "Claim was taken")}
        raise
    except Exception:
        with claim_agent.ACTIVE_CLAIMS_LOCK:
            claim_agent.ACTIVE_CLAIMS.discard(request.claim_id)
        raise
    return {"accepted": True}


def start_improvement_round(request: ImprovementStart) -> dict:
    """Start one improvement round or refuse a competing dispatch or round."""

    def work() -> None:
        _run_improvement(request.round_id)

    return _schedule_exclusive(
        "improvement",
        "improvement",
        lambda: (
            {"round_id": request.round_id, "status": "in_progress"},
            work,
        ),
    )


def resume_improvement_round(request: ImprovementResume) -> dict:
    """Record a handler review, then resume the improvement graph in background."""

    def prepare() -> tuple[dict, Callable[[], None]]:
        client = ImproverBackend(request.round_id)
        record = client.get_round()
        if record.get("status") not in (
            "awaiting_approval",
            "awaiting_recipe_approval",
        ):
            raise WorkRefusal("This improvement round is no longer waiting for review")
        history = record.get("history", [])
        history.append(
            {
                "type": request.decision,
                "reason": request.reason,
                "handler": request.handler,
                "at": datetime.now(UTC).isoformat(),
            }
        )
        client.save_state(
            {
                "status": "working",
                "review_handler": request.handler,
                "history": history,
            }
        )
        return (
            {"round_id": request.round_id, "status": "working"},
            lambda: _run_improvement(
                request.round_id,
                request.decision,
                request.reason,
            ),
        )

    return _schedule_exclusive("improvement", "improvement", prepare)


def _run_improvement(
    round_id: str, decision: str | None = None, reason: str | None = None
) -> None:
    try:
        if decision is None:
            improver.run_round(round_id)
        else:
            improver.resume_round(round_id, decision, reason or "")
    except Exception as error:
        try:
            client = ImproverBackend(round_id)
            record = client.get_round()
            if record.get("stop_requested"):
                status = "complete" if record.get("verdict_reached") else "stopped"
                client.save_state({"status": status})
            else:
                client.save_state(
                    {"status": "failed", "error": f"{type(error).__name__}: {error}"}
                )
        except httpx.HTTPError:
            logger.warning("Could not record failed improvement round", exc_info=True)
        raise


def request_improvement_stop(request: ImprovementStop) -> dict:
    """Acknowledge the app's durable improvement stop request."""
    return {"accepted": True, "round_id": request.round_id, "status": "stopping"}
