"""Models exposed by the UnderCover API."""

from typing import Literal

from pydantic import BaseModel, JsonValue

ClaimStatus = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
Outcome = Literal["approve", "decline", "refer"]


class ClaimSummary(BaseModel):
    claim_id: str
    summary: str
    amount_claimed_cents: int
    status: ClaimStatus


class ClaimDetail(ClaimSummary):
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    story: str
    items: list[dict[str, JsonValue]]
    documents: list[dict[str, JsonValue]]
    customer: dict[str, JsonValue]
    policy: dict[str, JsonValue]
    plan: dict[str, JsonValue]
    add_ons: list[dict[str, JsonValue]]


class PolicyWording(BaseModel):
    version: str
    text: str
