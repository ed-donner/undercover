"""The UnderCover backend: every operation of its API, under /api."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI

from backend import claims, db, documents, records, runs
from backend.models import Instructions
from backend.seed import seed

INSTRUCTIONS = Path(__file__).parent / "instructions"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database the first time the backend starts."""
    if not db.path().exists():
        seed()
    yield


api = APIRouter(prefix="/api")


@api.get("/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@api.get("/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and for working a claim."""
    return Instructions(
        queue=(INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        claim=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    )


api.include_router(claims.router)
api.include_router(records.router)
api.include_router(documents.router)
api.include_router(runs.router)

app = FastAPI(title="UnderCover", lifespan=lifespan)
app.include_router(api)
