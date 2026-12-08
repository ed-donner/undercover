"""Pydantic schemas for the UnderCover backend."""

from typing import Literal

from pydantic import BaseModel

ClaimStatus = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
DecisionType = Literal["approve", "decline", "refer"]


class ClaimItem(BaseModel):
    """A single claimed item or expense."""

    description: str
    category: str
    amount: float


class ClaimDocument(BaseModel):
    """A supporting document attached to a claim."""

    name: str
    type: str
    content: str


class ClaimStep(BaseModel):
    """A recorded step taken by the agent on a claim."""

    id: int
    claim_id: str
    step_type: str
    summary: str
    detail: str
    created_at: str


class PolicyPlan(BaseModel):
    """Coverage limits and deductible for a plan."""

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


class TripInfo(BaseModel):
    """Trip details on a policy."""

    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class PolicyRecord(BaseModel):
    """A customer's travel insurance policy and plan details."""

    policy_id: str
    customer_id: str
    plan: str
    plan_details: PolicyPlan
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: TripInfo
    travelers: list[str]
    status: str


class CustomerAddress(BaseModel):
    """A customer's postal address."""

    street: str
    city: str
    state: str
    zip: str


class PreviousClaim(BaseModel):
    """A historical claim on a customer's record."""

    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class CustomerRecord(BaseModel):
    """A customer's profile and prior claim history."""

    customer_id: str
    name: str
    email: str
    phone: str
    date_of_birth: str
    address: CustomerAddress
    customer_since: str
    previous_claims: list[PreviousClaim]


class HandlerRecord(BaseModel):
    """A claims handler who can review and sign off on claims."""

    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool


class ClaimSummary(BaseModel):
    """Queue summary for one claim."""

    claim_id: str
    policy_id: str
    customer_id: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    amount_claimed: float
    status: ClaimStatus
    decision: DecisionType | None
    payout: float | None
    sign_off_required: bool
    signed_off: bool
    paid: bool


class ClaimDetail(ClaimSummary):
    """Full claim view including documents, policy, customer, and agent steps."""

    story: str
    items: list[ClaimItem]
    documents: list[ClaimDocument]
    rationale: str | None
    policy_section: str | None
    signed_off_by: str | None
    signed_off_at: str | None
    paid_amount: float | None
    paid_at: str | None
    decided_at: str | None
    policy: PolicyRecord
    customer: CustomerRecord
    steps: list[ClaimStep]


class PolicyWordingResponse(BaseModel):
    """Policy wording text and version."""

    version: str
    content: str


class AgentInstructionsResponse(BaseModel):
    """Read-only agent instructions and active model name."""

    instructions: str
    model: str
    payout_approval_limit: float


class StepCreate(BaseModel):
    """Payload to record one agent step."""

    step_type: str
    summary: str
    detail: str


class DecisionCreate(BaseModel):
    """Payload to record a claim decision."""

    decision: DecisionType
    payout: float
    rationale: str
    policy_section: str


class PayRequest(BaseModel):
    """Payload to pay an approved claim."""

    amount: float


class SignOffRequest(BaseModel):
    """Payload for a handler to sign off on a high-value payout."""

    handler_id: str
