"""The backend's API, the agent's only way to reach claims, documents and runs.

Each function is one operation, named after its operation_id in the backend.
"""

from typing import Any, Literal, TypedDict

import httpx
from langchain_core.tools import ToolException

BASE_URL = "http://localhost:8000/api"

Json = dict[str, Any]
Document = Literal["policy_wording", "claims_manual"]


class Todo(TypedDict):
    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


class ApiError(ToolException):
    """The backend refused a request. As a ToolException, an agent is told why."""


def client() -> httpx.Client:
    """Return a client for the backend's API."""
    return httpx.Client(base_url=BASE_URL, timeout=10)


def call(method: str, path: str, body: Json | None = None) -> Any:
    """Call the API and return its answer, or raise ApiError with the reason."""
    with client() as http:
        response = http.request(method, path, json=body)
    if response.is_error:
        raise ApiError(response.json()["detail"])
    return response.json()


def list_claims() -> list[Json]:
    """List the claims queue in order."""
    return call("GET", "/claims")


def waiting_claims() -> list[Json]:
    """List the waiting claims, in queue order."""
    return [claim for claim in list_claims() if claim["status"] == "waiting"]


def get_claim(claim_id: str) -> Json:
    """Get one claim in full."""
    return call("GET", f"/claims/{claim_id}")


def get_policy(policy_id: str) -> Json:
    """Get one policy."""
    return call("GET", f"/policies/{policy_id}")


def get_claim_history(customer_id: str) -> Json:
    """Get a customer's earlier claims."""
    return call("GET", f"/customers/{customer_id}/history")


def get_instructions() -> dict[str, str]:
    """Get the agent's instructions for running the queue and for working a claim."""
    return call("GET", "/instructions")


def get_contents(document: Document) -> Json:
    """List the sections of the wording or the manual, with their topics."""
    return call("GET", f"/documents/{document}")


def start_claim(claim_id: str) -> Json:
    """Move a waiting claim to in progress."""
    return call("POST", f"/claims/{claim_id}/start")


def add_step(claim_id: str, kind: str, text: str) -> Json:
    """Record one step of the agent's work on a claim."""
    return call("POST", f"/claims/{claim_id}/steps", {"kind": kind, "text": text})


def read_section(claim_id: str, document: Document, section: int) -> Json:
    """Read a section of the wording or the manual for a claim."""
    body = {"document": document, "section": section}
    return call("POST", f"/claims/{claim_id}/reads", body)


def release_claim(claim_id: str, reason: str) -> Json:
    """Send a failed claim back to the queue, or to a handler after two failures."""
    return call("POST", f"/claims/{claim_id}/release", {"reason": reason})


def decide_claim(claim_id: str, decision: Json) -> Json:
    """Record the decision on a claim in progress."""
    return call("POST", f"/claims/{claim_id}/decision", decision)


def pay_claim(claim_id: str, amount: float) -> Json:
    """Pay an approved claim its payout."""
    return call("POST", f"/claims/{claim_id}/payment", {"amount": amount})


def start_run(max_claims: int) -> Json:
    """Start a run over the queue, capped at a number of claims."""
    return call("POST", "/runs", {"max_claims": max_claims})


def update_todos(run_id: int, todos: list[Todo]) -> Json:
    """Replace the to-do list of a run."""
    return call("PUT", f"/runs/{run_id}/todos", {"todos": todos})


def finish_run(run_id: int, summary: str) -> Json:
    """Finish a run with its summary."""
    return call("POST", f"/runs/{run_id}/finish", {"summary": summary})
