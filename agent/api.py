"""Every call the agent makes to the UnderCover backend, and its base URL."""

from typing import Any

import httpx

BACKEND_URL = "http://localhost:8001/api"


class ApiError(Exception):
    """An error response from the backend, such as a 404 or a 409."""


def client() -> httpx.Client:
    """Return a client for the backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Send one request and return its JSON, raising ApiError on an error."""
    with client() as backend:
        response = backend.request(method, path, json=body)
    if response.is_error:
        raise ApiError(f"{response.status_code}: {response.json()['detail']}")
    return response.json()


def list_claims() -> list[dict[str, Any]]:
    return request("GET", "/claims")


def get_claim(claim_id: str) -> dict[str, Any]:
    return request("GET", f"/claims/{claim_id}")


def get_policy(policy_id: str) -> dict[str, Any]:
    return request("GET", f"/policies/{policy_id}")


def get_plan(plan: str) -> dict[str, Any]:
    return request("GET", f"/plans/{plan}")


def get_customer(customer_id: str) -> dict[str, Any]:
    return request("GET", f"/customers/{customer_id}")


def list_sections(document: str) -> list[dict[str, str]]:
    return request("GET", f"/documents/{document}/sections")


def get_section(document: str, number: str) -> dict[str, str]:
    return request("GET", f"/documents/{document}/sections/{number}")


def get_instructions() -> dict[str, str]:
    return request("GET", "/instructions")


def start_claim(claim_id: str) -> None:
    request("POST", f"/claims/{claim_id}/start")


def record_decision(claim_id: str, decision: dict[str, Any]) -> dict[str, str]:
    return request("POST", f"/claims/{claim_id}/decision", decision)


def pay_claim(claim_id: str, amount: float) -> dict[str, float]:
    return request("POST", f"/claims/{claim_id}/payment", {"amount": amount})


def record_step(claim_id: str, kind: str, text: str) -> None:
    request("POST", f"/claims/{claim_id}/steps", {"kind": kind, "text": text[:600]})


def release_claim(claim_id: str, reason: str) -> None:
    request("POST", f"/claims/{claim_id}/release", {"reason": reason})


def start_run(cap: int) -> dict[str, Any]:
    return request("POST", "/runs", {"cap": cap})


def update_todos(run_id: int, todos: list[dict[str, str]]) -> None:
    request("POST", f"/runs/{run_id}/todos", {"todos": todos})


def finish_run(run_id: int, summary: str) -> None:
    request("POST", f"/runs/{run_id}/finish", {"summary": summary})
