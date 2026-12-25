"""The UnderCover claims API."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import JsonValue

from backend.models import (
    Activity,
    ActivityInput,
    Claim,
    Decision,
    Payment,
    ProcessAccepted,
    Retry,
    SignOff,
    Start,
    Text,
)
from backend.processing import (
    ClaimProcessor,
    ModelFactory,
    ProcessingUnavailableError,
    configured_model,
)
from backend.store import Store
from backend.workflow import ConflictError, Workflow


def storage(request: Request) -> Store:
    return request.app.state.store


Database = Annotated[Store, Depends(storage)]


def create_app(
    database: str | Path | None = None,
    *,
    model_factory: ModelFactory = configured_model,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        path = database or os.getenv("DATABASE_PATH", "undercover.sqlite3")
        app.state.store = Store(path)
        app.state.store.initialize()
        yield

    application = FastAPI(title="UnderCover", lifespan=lifespan)
    application.include_router(router)
    application.state.processor = ClaimProcessor(model_factory)

    @application.exception_handler(LookupError)
    async def missing(_request: Request, error: LookupError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @application.exception_handler(ConflictError)
    async def conflict(_request: Request, error: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @application.exception_handler(ProcessingUnavailableError)
    async def unavailable(
        _request: Request, error: ProcessingUnavailableError
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(error)})

    return application


router = APIRouter()


@router.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@router.get("/api/claims", operation_id="list_claims")
def claims(store: Database) -> list[Claim]:
    """List claims in queue order."""
    return store.claims()


@router.get("/api/claims/{claim_id}", operation_id="get_claim")
def claim(claim_id: str, store: Database) -> Claim:
    """Read a complete claim and its processing state."""
    return store.claim(claim_id)


@router.get("/api/policies/{policy_id}", operation_id="get_policy")
def policy(policy_id: str, store: Database) -> dict[str, JsonValue]:
    """Read a policy including its trip and add-ons."""
    return store.get_record("policies", policy_id)


@router.get("/api/customers/{customer_id}", operation_id="get_customer")
def customer(customer_id: str, store: Database) -> dict[str, JsonValue]:
    """Read customer details and prior claim history."""
    return store.get_record("customers", customer_id)


@router.get("/api/plans", operation_id="get_plans")
def plans(store: Database) -> dict[str, JsonValue]:
    """Read plans, limits, deductibles and available add-ons."""
    return store.get_record("plans", "current")


@router.get("/api/handlers", operation_id="get_handlers")
def handlers(store: Database) -> list[dict[str, JsonValue]]:
    """List handlers and their sign-off eligibility."""
    return store.records("handlers")


@router.get("/api/policy-wording", operation_id="get_policy_wording")
def wording(store: Database) -> Text:
    """Read the complete policy wording."""
    return Text.model_validate(store.get_record("wording", "current"))


@router.get("/api/instructions", operation_id="get_instructions")
def instructions(store: Database) -> Text:
    """Read the agent's instructions."""
    return Text.model_validate(store.get_record("instructions", "current"))


@router.get("/api/claims/{claim_id}/activity", operation_id="get_activity")
def activity(claim_id: str, store: Database) -> list[Activity]:
    """Read ordered operational activity for a claim."""
    return store.activity(claim_id)


@router.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start(claim_id: str, body: Start, store: Database) -> Claim:
    """Reserve a waiting claim for an agent thread."""
    Workflow(store).start(claim_id, body)
    return store.claim(claim_id)


@router.post(
    "/api/claims/{claim_id}/process", operation_id="process_claim", status_code=202
)
def process(
    claim_id: str, background_tasks: BackgroundTasks, request: Request, store: Database
) -> ProcessAccepted:
    """Reserve a waiting claim and dispatch agent execution in the background."""
    return request.app.state.processor.accept(claim_id, store, background_tasks)


@router.post("/api/claims/{claim_id}/retry", operation_id="retry_claim")
def retry(claim_id: str, body: Retry, store: Database) -> Claim:
    """Reserve a fresh attempt for a failed undecided claim."""
    Workflow(store).retry(claim_id, body)
    return store.claim(claim_id)


@router.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def decide(claim_id: str, body: Decision, store: Database) -> Claim:
    """Record an agent decision and its payout calculation."""
    Workflow(store).decide(claim_id, body)
    return store.claim(claim_id)


@router.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off(claim_id: str, body: SignOff, store: Database) -> Claim:
    """Record an eligible handler's sign-off for a larger approval."""
    Workflow(store).sign_off(claim_id, body)
    return store.claim(claim_id)


@router.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay(claim_id: str, body: Payment, store: Database) -> Claim:
    """Make a separate simulated payment for the approved amount."""
    Workflow(store).pay(claim_id, body)
    return store.claim(claim_id)


@router.post("/api/claims/{claim_id}/activity", operation_id="record_activity")
def record_activity(
    claim_id: str, body: ActivityInput, store: Database
) -> list[Activity]:
    """Append a tool action, result summary or run failure."""
    Workflow(store).add_activity(claim_id, body)
    return store.activity(claim_id)


app = create_app()
