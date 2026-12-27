"""The shapes of the backend API's inputs and outputs."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "left_for_handler"
]
DecisionKind = Literal["approve", "decline", "refer"]
StepKind = Literal["message", "tool_call", "tool_result", "error"]
DocumentName = Literal["policy_wording", "claims_manual"]
TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]


class NewDecision(BaseModel):
    decision: DecisionKind
    payout: float
    reason: str
    policy_section: str

    @model_validator(mode="after")
    def payout_fits_decision(self) -> Self:
        """Only an approval pays, and it pays more than nothing."""
        if self.decision == "approve" and self.payout <= 0:
            raise ValueError("An approval needs a payout above $0.00")
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("A decline or a referral pays $0.00")
        return self


class NewPayment(BaseModel):
    amount: float


class NewSignOff(BaseModel):
    handler_id: str


class NewRelease(BaseModel):
    reason: str


class NewStep(BaseModel):
    kind: StepKind
    text: str


class Step(NewStep):
    step_id: int
    created_at: str


class Instructions(BaseModel):
    queue: str
    claim: str


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(NewDecision):
    decided_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_off_at: str


class Payment(BaseModel):
    amount: float
    paid_at: str


class Todo(BaseModel):
    content: str
    status: TodoStatus


class NewRun(BaseModel):
    max_claims: Annotated[int, Field(ge=1)]


class NewTodos(BaseModel):
    todos: list[Todo]


class NewSummary(BaseModel):
    summary: str


class Run(NewRun):
    run_id: int
    todos: list[Todo]
    summary: str | None
    started_at: str
    finished_at: str | None


class NewRead(BaseModel):
    document: DocumentName
    section: int


class Read(NewRead):
    read_id: int
    title: str
    read_at: str


class Section(NewRead):
    name: str
    version: str
    title: str
    text: str


class SectionSummary(BaseModel):
    section: int
    title: str
    topics: list[str]


class Contents(BaseModel):
    document: DocumentName
    name: str
    version: str
    sections: list[SectionSummary]


class ClaimSummary(BaseModel):
    claim_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    summary: str
    submitted_on: str
    amount_claimed: float
    status: Status
    failures: int
    decision: DecisionKind | None
    payout: float | None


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
    failures: int
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None
    reads: list[Read]


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class ClaimHistory(BaseModel):
    customer_id: str
    name: str
    previous_claims: list[PreviousClaim]


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool
