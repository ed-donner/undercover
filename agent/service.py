"""HTTP service for durable claim graph work and resumption."""

import os
import threading
from datetime import UTC, datetime
from http import HTTPStatus

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import dispatcher, improver
from agent import main as agent
from agent.connection import backend_client
from agent.improver_api import ImproverBackend

app = FastAPI(title="UnderCover Agent")
BACKEND_URL = os.getenv("UNDERCOVER_BACKEND", "http://127.0.0.1:8000")
RUN_LOCK = threading.Lock()
RUN_ACTIVE = {"value": False}
RUN_KIND = {"value": ""}


class DispatchRequest(BaseModel):
    """Concurrency requested for the next queue dispatch."""

    concurrency: int = Field(ge=1, le=25)


class EvaluationRequest(BaseModel):
    """Evaluation set, sample size and dispatcher concurrency."""

    dataset: str = Field(pattern="^(queue|held_out)$")
    size: str = Field(pattern="^(whole|tiny)$")
    concurrency: int = Field(ge=1, le=25)


class ImprovementResumeRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(min_length=1, max_length=2000)
    handler: str = Field(min_length=1)


def run_thread(claim_id: str) -> str:
    """Continue or start one claim using the thread id stored by the backend."""
    with agent.ACTIVE_CLAIMS_LOCK:
        agent.ACTIVE_CLAIMS.add(claim_id)
    try:
        with backend_client(BACKEND_URL, timeout=10) as client:
            claim = client.get(f"/api/claims/{claim_id}")
            claim.raise_for_status()
            details = claim.json()
            thread_id = details.get("thread_id", claim_id)
            configuration = details.get("configuration")
        return agent.work_claim(
            claim_id,
            agent.model(configuration),
            thread_id,
            context={"configuration": configuration},
        )
    finally:
        with agent.ACTIVE_CLAIMS_LOCK:
            agent.ACTIVE_CLAIMS.discard(claim_id)


def run_resumed_thread(claim_id: str) -> None:
    """Resume a paused claim in the background after handler review."""
    with agent.ACTIVE_CLAIMS_LOCK:
        agent.ACTIVE_CLAIMS.add(claim_id)
    try:
        with backend_client(BACKEND_URL, timeout=10) as client:
            response = client.get(f"/api/claims/{claim_id}")
            response.raise_for_status()
            claim = response.json()
        thread_id = claim.get("thread_id", claim_id)
        configuration = claim.get("configuration")
        agent.work_claim(
            claim_id,
            agent.model(configuration),
            thread_id,
            context={"configuration": configuration},
            resume_only=True,
        )
    finally:
        with agent.ACTIVE_CLAIMS_LOCK:
            agent.ACTIVE_CLAIMS.discard(claim_id)


@app.post("/claims/{claim_id}/run", operation_id="run_claim_thread")
def run_claim_thread(claim_id: str) -> dict[str, str]:
    """Start a claim graph thread after the backend has queued it."""
    try:
        return {"result": run_thread(claim_id)}
    except httpx.HTTPError as error:
        raise HTTPException(502, "The backend could not be reached") from error


@app.post("/claims/{claim_id}/resume", operation_id="resume_claim")
def resume_claim_thread(claim_id: str) -> dict[str, object]:
    """Accept a paused claim and resume it in the background."""
    try:
        with backend_client(BACKEND_URL, timeout=10) as client:
            response = client.get(f"/api/claims/{claim_id}")
            response.raise_for_status()
            claim = response.json()
        thread_id = claim.get("thread_id", claim_id)
        configuration = claim.get("configuration")
        if not agent.claim_is_paused(thread_id, configuration):
            raise HTTPException(409, "Claim is not paused for a handler response")
        with agent.ACTIVE_CLAIMS_LOCK:
            if claim_id in agent.ACTIVE_CLAIMS:
                raise HTTPException(409, "Claim is already being worked")
        if claim["status"] == "sent_back":
            with backend_client(BACKEND_URL, timeout=10) as client:
                client.post(f"/api/claims/{claim_id}/start").raise_for_status()
        elif claim["status"] != "decided" or claim.get("paid_amount") is None:
            raise HTTPException(409, "Claim is not waiting for handler review")
        thread = threading.Thread(
            target=run_resumed_thread, args=(claim_id,), daemon=True
        )
        thread.start()
        return {"accepted": True}
    except httpx.HTTPStatusError as error:
        raise HTTPException(
            error.response.status_code, "Claim could not be resumed"
        ) from error
    except httpx.HTTPError as error:
        raise HTTPException(502, "The backend could not be reached") from error


def run_dispatch(run_id: str, concurrency: int) -> None:
    """Work a created dispatch in the service background."""
    try:
        dispatcher.dispatch(run_id, concurrency)
    finally:
        with RUN_LOCK:
            RUN_ACTIVE["value"] = False
            RUN_KIND["value"] = ""


def run_evaluation(run_id: str, claim_ids: list[str], concurrency: int) -> None:
    """Work evaluation copies using the regular claim worker."""
    global_active = RUN_ACTIVE
    try:
        dispatcher.dispatch(run_id, concurrency, claim_ids, evaluation=True)
    finally:
        with RUN_LOCK:
            global_active["value"] = False
            RUN_KIND["value"] = ""


@app.post("/dispatch", operation_id="start_queue_dispatch")
def start_queue_dispatch(request: DispatchRequest) -> dict:
    """Create and start one background dispatch or refuse a concurrent run."""
    with RUN_LOCK:
        if RUN_ACTIVE["value"]:
            raise HTTPException(409, f"A {RUN_KIND['value']} is already running")
        RUN_ACTIVE["value"] = True
        RUN_KIND["value"] = "dispatch"
    try:
        run_id = dispatcher.new_run(request.concurrency)
    except httpx.HTTPError as error:
        with RUN_LOCK:
            RUN_ACTIVE["value"] = False
            RUN_KIND["value"] = ""
        raise HTTPException(502, "The backend could not create the dispatch") from error
    thread = threading.Thread(
        target=run_dispatch, args=(run_id, request.concurrency), daemon=True
    )
    thread.start()
    return {"run_id": run_id, "status": "in_progress"}


@app.post("/evaluations", operation_id="start_evaluation")
def start_evaluation(request: EvaluationRequest) -> dict:
    """Create evaluation copies and run them in the background."""
    with RUN_LOCK:
        if RUN_ACTIVE["value"]:
            raise HTTPException(409, f"A {RUN_KIND['value']} is already running")
        RUN_ACTIVE["value"] = True
        RUN_KIND["value"] = "evaluation"
    try:
        with backend_client(BACKEND_URL, timeout=60) as client:
            response = client.post("/api/evaluations/create", json=request.model_dump())
            response.raise_for_status()
            run = response.json()
    except httpx.HTTPError as error:
        with RUN_LOCK:
            RUN_ACTIVE["value"] = False
            RUN_KIND["value"] = ""
        if (
            isinstance(error, httpx.HTTPStatusError)
            and error.response.status_code == HTTPStatus.CONFLICT
        ):
            raise HTTPException(
                HTTPStatus.CONFLICT, "A dispatch or evaluation is already running"
            ) from error
        raise HTTPException(
            502, "The backend could not create the evaluation"
        ) from error
    thread = threading.Thread(
        target=run_evaluation,
        args=(run["run_id"], run["claim_ids"], request.concurrency),
        daemon=True,
    )
    thread.start()
    return {"run_id": run["run_id"], "status": "in_progress"}


def run_improvement(
    round_id: str, resume: ImprovementResumeRequest | None = None
) -> None:
    """Run or resume one durable improvement round in the background."""
    try:
        if resume is None:
            improver.run_round(round_id)
        else:
            improver.resume_round(round_id, resume.decision, resume.reason)
    except Exception as error:
        try:
            client = ImproverBackend(round_id)
            round_record = client.get_round()
            if round_record.get("stop_requested"):
                status = (
                    "complete" if round_record.get("verdict_reached") else "stopped"
                )
                client.save_state({"status": status})
            else:
                client.save_state(
                    {"status": "failed", "error": f"{type(error).__name__}: {error}"}
                )
        except httpx.HTTPError:
            pass
    finally:
        with RUN_LOCK:
            RUN_ACTIVE["value"] = False
            RUN_KIND["value"] = ""


@app.post("/improvements/start", operation_id="start_improvement_round")
def start_improvement_round(request: dict) -> dict:
    """Start one improvement round or refuse a conflicting work item."""
    round_id = request.get("round_id")
    if not round_id:
        raise HTTPException(422, "A round id is required")
    with RUN_LOCK:
        if RUN_ACTIVE["value"]:
            raise HTTPException(409, f"A {RUN_KIND['value']} is already running")
        RUN_ACTIVE["value"] = True
        RUN_KIND["value"] = "improvement"
    thread = threading.Thread(target=run_improvement, args=(round_id,), daemon=True)
    thread.start()
    return {"round_id": round_id, "status": "in_progress"}


@app.post("/improvements/{round_id}/resume", operation_id="resume_improvement_round")
def resume_improvement_round(round_id: str, request: ImprovementResumeRequest) -> dict:
    """Record the reviewer and resume the paused improver thread."""
    with RUN_LOCK:
        if RUN_ACTIVE["value"]:
            raise HTTPException(409, f"A {RUN_KIND['value']} is already running")
        RUN_ACTIVE["value"] = True
        RUN_KIND["value"] = "improvement"
    try:
        client = ImproverBackend(round_id)
        record = client.get_round()
        if record.get("status") not in (
            "awaiting_approval",
            "awaiting_recipe_approval",
        ):
            raise HTTPException(
                409, "This improvement round is no longer waiting for review"
            )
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
    except httpx.HTTPStatusError as error:
        with RUN_LOCK:
            RUN_ACTIVE["value"] = False
            RUN_KIND["value"] = ""
        raise HTTPException(
            error.response.status_code, "This improvement round can no longer resume"
        ) from error
    except Exception:
        with RUN_LOCK:
            RUN_ACTIVE["value"] = False
            RUN_KIND["value"] = ""
        raise
    thread = threading.Thread(
        target=run_improvement,
        args=(round_id, request),
        daemon=True,
    )
    thread.start()
    return {"round_id": round_id, "status": "working"}


@app.post("/improvements/{round_id}/stop", operation_id="request_improvement_stop")
def request_improvement_stop(round_id: str) -> dict:
    """Acknowledge the backend's durable stop request."""
    return {"round_id": round_id, "status": "stopping"}


@app.on_event("startup")
def stop_interrupted_runs() -> None:
    """Close stale run records before accepting new work after a restart."""
    try:
        with backend_client(BACKEND_URL, timeout=5) as client:
            client.post("/api/runs/stop-active").raise_for_status()
            client.post("/api/improvements/stop-interrupted").raise_for_status()
    except httpx.HTTPError:
        return


def main() -> None:
    """Load local environment and run the agent service."""
    load_dotenv(override=True)
    if not os.getenv("UNDERCOVER_API_KEY"):
        raise SystemExit(
            "UNDERCOVER_API_KEY is missing; add it to .env to start the agent service"
        )
    uvicorn.run(
        "agent.service:app",
        host="127.0.0.1",
        port=int(os.getenv("UNDERCOVER_AGENT_PORT", "8002")),
        reload=True,
    )


if __name__ == "__main__":
    main()
