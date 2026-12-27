"""UnderCover's records: policies, customers' claim histories and the handlers."""

from fastapi import APIRouter

from backend import db
from backend.models import ClaimHistory, Handler, Policy

POLICY = "SELECT record FROM policies WHERE policy_id = ?"
CUSTOMER = "SELECT record FROM customers WHERE customer_id = ?"

router = APIRouter()


@router.get("/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> Policy:
    """Get one policy, with its plan, add-ons, trip and travelers."""
    with db.connect() as connection:
        return Policy.model_validate(db.record(connection, POLICY, policy_id))


@router.get("/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> ClaimHistory:
    """Get a customer's name and earlier claims, without their contact details."""
    with db.connect() as connection:
        return ClaimHistory.model_validate(db.record(connection, CUSTOMER, customer_id))


@router.get("/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with db.connect() as connection:
        rows = connection.execute("SELECT record FROM handlers").fetchall()
    return [Handler.model_validate_json(row["record"]) for row in rows]
