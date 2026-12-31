"""AgentCore Runtime entrypoint for UnderCover's claim agent."""

import asyncio
import logging
import os
import random
import threading
from collections.abc import Callable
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


class RunRequest(Payload):
    run_id: str = Field(min_length=1)


class RoundRequest(Payload):
    round_id: str = Field(min_length=1)


class CarryRoundRequest(Payload):
    round_id: str = Field(min_length=1)
    proposal_id: str = Field(min_length=1)


OPERATIONS: dict[str, type[Payload]] = {
    "work_run": RunRequest,
    "work_round": RoundRequest,
    "carry_round_on": CarryRoundRequest,
    "run_claim_thread": ClaimRequest,
    "resume_claim": ClaimRequest,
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


def _start_task(name: str, work: Callable[[], None]) -> None:
    task_id = app.add_async_task(name)
    thread = threading.Thread(
        target=_run_task,
        args=(task_id, work),
        daemon=True,
    )
    try:
        thread.start()
    except Exception:
        app.complete_async_task(task_id)
        raise


def _run_task(task_id: int, work: Callable[[], None]) -> None:
    try:
        work()
    except Exception:
        logger.exception("Background agent work failed")
    finally:
        app.complete_async_task(task_id)


def _with_heartbeat(kind: str, work_id: str, work: Callable[[], None]) -> None:
    """Refresh one app lease each minute while its background task is active."""
    endpoint = (
        f"/api/runs/{work_id}/heartbeat"
        if kind == "run"
        else f"/api/improvements/{work_id}/heartbeat"
        if kind == "round"
        else f"/api/claims/{work_id}/heartbeat"
    )
    finished = threading.Event()

    def beat() -> None:
        while not finished.wait(60):
            try:
                with backend_client(BACKEND_URL, timeout=10) as client:
                    client.post(endpoint).raise_for_status()
            except httpx.HTTPError:
                logger.warning("Could not refresh %s heartbeat", kind, exc_info=True)

    heartbeat = threading.Thread(target=beat, daemon=True)
    heartbeat.start()
    try:
        work()
    finally:
        finished.set()
        heartbeat.join(timeout=1)


def _read_run(run_id: str) -> dict:
    with backend_client(BACKEND_URL, timeout=10) as client:
        response = client.get(f"/api/runs/{run_id}/work")
        response.raise_for_status()
        return response.json()


def work_run(request: RunRequest) -> dict:
    """Work one app-created dispatch or evaluation run in the background."""
    try:
        run = _read_run(request.run_id)
    except httpx.HTTPStatusError as error:
        if error.response.status_code == HTTPStatus.NOT_FOUND:
            return {"refused": "Run was not created by the app"}
        if error.response.status_code == HTTPStatus.CONFLICT:
            return {"refused": "Run is not running"}
        raise
    if run.get("status") != "in_progress":
        return {"refused": "Run is not running"}
    evaluation = run.get("run_type") == "evaluation"
    claim_ids = (
        [item["claim_id"] for item in run.get("items", [])] if evaluation else None
    )

    def work() -> None:
        def dispatch() -> None:
            dispatcher.dispatch(
                request.run_id,
                run.get("concurrency", 3),
                claim_ids,
                evaluation=evaluation,
            )

        try:
            _with_heartbeat("run", request.run_id, dispatch)
        except Exception as error:
            try:
                with backend_client(BACKEND_URL, timeout=10) as client:
                    client.post(
                        f"/api/runs/{request.run_id}/stop",
                        json={"reason": f"The agent failed: {type(error).__name__}"},
                    ).raise_for_status()
            except httpx.HTTPError:
                logger.warning("Could not stop failed run %s", request.run_id)
            raise

    _start_task(f"run:{request.run_id}", work)
    return {"accepted": True, "run_id": request.run_id}


def work_round(request: RoundRequest) -> dict:
    """Work one open app-created improvement round in the background."""
    try:
        record = ImproverBackend(request.round_id).get_round_for_work()
    except httpx.HTTPStatusError as error:
        if error.response.status_code == HTTPStatus.NOT_FOUND:
            return {"refused": "Improvement round was not created by the app"}
        if error.response.status_code == HTTPStatus.CONFLICT:
            return {"refused": "Improvement round is not open for work"}
        raise
    if record.get("status") != "starting" or record.get("stop_requested"):
        return {"refused": "Improvement round is not open for work"}

    def work() -> None:
        _with_heartbeat(
            "round", request.round_id, lambda: _run_improvement(request.round_id)
        )

    _start_task(f"round:{request.round_id}", work)
    return {"accepted": True, "round_id": request.round_id}


def carry_round_on(request: CarryRoundRequest) -> dict:
    """Continue a reviewed round using its app-recorded proposal decision."""
    try:
        record = ImproverBackend(request.round_id).get_round_for_work()
    except httpx.HTTPStatusError as error:
        if error.response.status_code == HTTPStatus.NOT_FOUND:
            return {"refused": "Improvement round was not found"}
        if error.response.status_code == HTTPStatus.CONFLICT:
            return {"refused": "The proposal review is no longer open"}
        raise
    review = record.get("proposal_review", {})
    if (
        record.get("status") != "working"
        or record.get("stop_requested")
        or review.get("proposal_id") != request.proposal_id
    ):
        return {"refused": "The proposal review is no longer open"}

    def work() -> None:
        _with_heartbeat(
            "round",
            request.round_id,
            lambda: _run_improvement(
                request.round_id, review["decision"], review["reason"]
            ),
        )

    _start_task(f"carry-round:{request.round_id}", work)
    return {"accepted": True, "round_id": request.round_id}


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


def _resume_claim_work(claim_id: str) -> None:
    """Heartbeat a resumed claim and release its app lease when the thread ends."""
    try:
        _with_heartbeat(
            "claim", claim_id, lambda: _work_claim(claim_id, resume_only=True)
        )
    finally:
        try:
            with backend_client(BACKEND_URL, timeout=10) as client:
                client.post(f"/api/claims/{claim_id}/resume-stop").raise_for_status()
        except httpx.HTTPError:
            logger.warning("Could not clear claim resume lease for %s", claim_id)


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
        with backend_client(BACKEND_URL, timeout=10) as client:
            response = client.post(f"/api/claims/{request.claim_id}/resume-start")
            response.raise_for_status()
        _start_task(
            f"resume:{request.claim_id}",
            lambda: _resume_claim_work(request.claim_id),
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
                    {
                        "status": "failed",
                        "stop_reason": f"The agent failed: {type(error).__name__}",
                        "error": f"{type(error).__name__}: {error}",
                    }
                )
        except httpx.HTTPError:
            logger.warning("Could not record failed improvement round", exc_info=True)
        raise
