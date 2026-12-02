"""Models exposed by the UnderCover API."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, JsonValue, StringConstraints, model_validator

ClaimStatus = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
Outcome = Literal["approve", "decline", "refer"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Cents = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]
EventType = Literal[
    "started",
    "claim_read",
    "policy_wording_read",
    "decided",
    "failed",
    "signed_off",
    "paid",
]


class ClaimState(BaseModel):
    claim_id: str
    status: ClaimStatus


class Decision(BaseModel):
    outcome: Outcome
    payout_cents: Cents
    reason: str
    policy_section: int
    policy_title: str
    policy_wording_version: str
    decided_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_at: str


class Payment(BaseModel):
    amount_cents: Cents
    paid_at: str


class Activity(BaseModel):
    event_id: int
    thread_id: str | None
    event_type: EventType
    occurred_at: str


class ClaimSummary(ClaimState):
    summary: str
    amount_claimed_cents: int
    outcome: Outcome | None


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
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None
    activity: list[Activity]


class PolicyWording(BaseModel):
    version: str
    text: str


class Handler(BaseModel):
    handler_id: str
    name: str
    can_approve_over_limit: bool


class ThreadInput(BaseModel):
    thread_id: Text


class DecisionInput(ThreadInput):
    outcome: Outcome
    payout_cents: Cents
    reason_sentences: Annotated[list[Text], Field(min_length=2, max_length=3)]
    policy_section: Annotated[int, Field(strict=True, gt=0)]

    @model_validator(mode="after")
    def validate_payout(self) -> "DecisionInput":
        """Require positive payouts only for approvals."""
        if (self.outcome == "approve") != (self.payout_cents > 0):
            raise ValueError(
                "Approvals require a positive payout and other decisions require zero"
            )
        return self


class SignOffInput(BaseModel):
    handler_id: Text


class PaymentInput(BaseModel):
    amount_cents: Cents


class DecisionResult(ClaimState):
    decision: Decision


class SignOffResult(ClaimState):
    sign_off: SignOff


class Instructions(BaseModel):
    text: str


class ActivityInput(ThreadInput):
    event_type: Literal["claim_read", "policy_wording_read"]
