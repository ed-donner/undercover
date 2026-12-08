"""The shapes the API takes and returns."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

Status = Literal["waiting", "in_progress", "awaiting_signoff", "decided"]
Decision = Literal["approve", "decline", "refer"]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class ClaimSummary(BaseModel):
    claim_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    submitted_on: str
    status: Status
    decision: Decision | None
    payout: float | None


class Claim(ClaimSummary):
    policy_id: str
    incident_date: str
    incident_location: str
    story: str
    items: list[Item]
    documents: list[Document]
    reason: str | None
    policy_section: str | None
    decided_at: str | None
    signed_off_by: str | None
    signed_off_at: str | None
    paid_amount: float | None
    paid_at: str | None


class Text(BaseModel):
    text: str


class Instructions(BaseModel):
    queue: str
    claim: str


class SectionSummary(BaseModel):
    number: str
    title: str


class Section(SectionSummary):
    text: str


class Step(BaseModel):
    kind: str
    text: str
    created_at: str


class NewStep(BaseModel):
    kind: str
    text: str


class NewDecision(BaseModel):
    decision: Decision
    payout: float = Field(ge=0)
    reason: str
    policy_section: str

    @model_validator(mode="after")
    def no_payout_unless_approved(self) -> Self:
        """Only an approval carries a payout."""
        if self.decision != "approve" and self.payout > 0:
            raise ValueError(f"A {self.decision} has no payout")
        return self


class Payment(BaseModel):
    amount: float = Field(gt=0)


class SignOff(BaseModel):
    handler_id: str
