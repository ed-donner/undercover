"""The UnderCover backend."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from backend.schemas import ClaimDetail, ClaimSummary, PolicyWording
from backend.store import ROOT, MissingRecord, Store


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Prepare the SQLite database for API requests."""
    path = Path(os.getenv("UNDERCOVER_DB") or ROOT / "undercover.sqlite3")
    store = Store(path)
    store.initialize()
    application.state.store = store
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


@app.exception_handler(MissingRecord)
async def missing_record(_request: Request, error: MissingRecord) -> JSONResponse:
    """Report an unknown record."""
    return JSONResponse({"detail": str(error)}, status_code=404)


def get_store(request: Request) -> Store:
    """Access the initialized store."""
    return request.app.state.store


Database = Annotated[Store, Depends(get_store)]


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(store: Database) -> list[ClaimSummary]:
    """List the claims in queue order."""
    return store.list_claims()


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, store: Database) -> ClaimDetail:
    """Read a claim and its supporting records."""
    return store.get_claim(claim_id)


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording(store: Database) -> PolicyWording:
    """Read the current policy wording."""
    return store.wording
