"""Pydantic schemas for the UnderCover backend."""

from typing import Literal

from pydantic import BaseModel

ClaimStatus = Literal[
    "waiting",
    "in_progress",
    "waiting_for_sign_off",
    "decided",
    "left_for_handler",
]
DecisionType = Literal["approve", "decline", "refer"]
TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]
DocName = Literal["policy_wording", "claims_manual"]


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
    attempts: int
    failure_reason: str | None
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
    """Read-only queue and claim agent instructions with active model settings."""

    queue_instructions: str
    claim_instructions: str
    model: str
    payout_approval_limit: float


class DocumentSectionSummary(BaseModel):
    """Index entry for one section of a guidance document."""

    doc_name: DocName
    section_id: str
    title: str


class DocumentSection(DocumentSectionSummary):
    """Full text for one section of a guidance document."""

    content: str


class DocumentSearchRequest(BaseModel):
    """Search query across policy wording and claims manual sections."""

    query: str


class DocumentSearchHit(DocumentSection):
    """Matching guidance section from a search query."""

    snippet: str


class RunCreateRequest(BaseModel):
    """Payload to start a queue agent run."""

    cap: int
    target_claim_id: str


class RunTodoInput(BaseModel):
    """A single to-do item in a queue run."""

    claim_id: str
    title: str
    status: TodoStatus
    note: str


class RunTodosReplaceRequest(BaseModel):
    """Payload replacing the current run's to-do list."""

    todos: list[RunTodoInput]


class RunFinishRequest(BaseModel):
    """Payload completing a queue agent run with a handler summary."""

    summary: str


class RunTodoItem(RunTodoInput):
    """Stored to-do item for a queue run."""

    id: int
    run_id: str
    position: int


class AgentRunResponse(BaseModel):
    """A queue agent run and its live to-do list."""

    run_id: str
    cap: int
    target_claim_id: str
    status: str
    summary: str | None
    started_at: str
    finished_at: str | None
    todos: list[RunTodoItem]


class CurrentRunResponse(BaseModel):
    """Wrapper for the latest queue run, or null before any run."""

    run: AgentRunResponse | None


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


class FailClaimRequest(BaseModel):
    """Payload recording a failed claim attempt."""

    reason: str
