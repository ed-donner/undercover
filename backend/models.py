"""The shapes of the API's requests and responses."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Status = Literal["waiting", "in_progress", "awaiting_sign_off", "decided"]
DecisionKind = Literal["approve", "decline", "refer"]
StepKind = Literal["tool_call", "tool_result", "message"]


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    submitted_on: str
    status: Status


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    status: Status


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class Plan(BaseModel):
    plan: str
    name: str
    trip_cancellation_max: float
    trip_delay_waiting_hours: int
    trip_delay_max: float
    baggage_delay_waiting_hours: int
    baggage_delay_max: float
    baggage_max: float
    per_item_limit: float
    passport_max: float
    emergency_medical_max: float
    deductible: float
    deductible_applies_to: list[str]


class AddOn(BaseModel):
    add_on: str
    name: str
    effect: str
    electronics_per_item_limit: float | None = None


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Customer(BaseModel):
    customer_id: str
    name: str
    customer_since: str
    previous_claims: list[PreviousClaim]


class Decision(BaseModel):
    decision: DecisionKind
    payout: float
    reason: str
    policy_section: str
    decided_at: str


class HandlerName(BaseModel):
    handler_id: str
    name: str


class Payment(BaseModel):
    amount: float
    signed_off_by: HandlerName | None
    paid_at: str


class Step(BaseModel):
    step_id: int
    thread_id: str
    kind: StepKind
    name: str
    content: str
    created_at: str


class ClaimDetail(BaseModel):
    claim: Claim
    policy: Policy
    plan: Plan
    add_ons: list[AddOn]
    customer: Customer
    decision: Decision | None
    payment: Payment | None
    steps: list[Step]


class Text(BaseModel):
    text: str


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    can_approve_over_limit: bool


class ClaimStatus(BaseModel):
    claim_id: str
    status: Status


class StepIn(BaseModel):
    thread_id: str = Field(min_length=1)
    kind: StepKind
    name: str = Field(min_length=1)
    content: str


class DecisionIn(BaseModel):
    decision: DecisionKind
    payout: float = Field(ge=0)
    reason: str = Field(min_length=1)
    policy_section: str = Field(min_length=1)

    @model_validator(mode="after")
    def payout_matches_decision(self) -> "DecisionIn":
        """Check an approval pays something and a decline or referral pays nothing."""
        if self.decision == "approve" and self.payout <= 0:
            raise ValueError("An approval needs a payout of more than zero")
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("A decline or a referral has a payout of zero")
        return self


class PaymentIn(BaseModel):
    amount: float = Field(gt=0)


class SignOffIn(BaseModel):
    handler_id: str = Field(min_length=1)
