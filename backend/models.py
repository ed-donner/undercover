"""Shared storage and API contracts."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

Money = Annotated[Decimal, Field(ge=0, decimal_places=2, allow_inf_nan=False)]
State = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
Outcome = Literal["approve", "decline", "refer"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Start(Input):
    thread_id: str = Field(min_length=1)


class Retry(Start):
    failed_thread_id: str = Field(min_length=1)


class Decision(Input):
    thread_id: str = Field(min_length=1)
    outcome: Outcome
    payout: Money
    calculation: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    policy_references: list[Annotated[int, Field(ge=1, le=12)]] = Field(min_length=1)


class SignOff(Input):
    handler_id: str = Field(min_length=1)


class Payment(Input):
    amount: Money
    decision_thread_id: str = Field(min_length=1)


class ActivityInput(Input):
    thread_id: str = Field(min_length=1)
    kind: Literal["tool_action", "tool_result", "run_failure"]
    summary: str = Field(min_length=1, max_length=1000)


class Activity(BaseModel):
    id: int
    claim_id: str
    thread_id: str
    timestamp: str
    kind: str
    summary: str


class SignOffRecord(BaseModel):
    handler_id: str
    timestamp: str
    decision_id: int
    amount: Money


class PaymentRecord(BaseModel):
    timestamp: str
    amount: Money


class Claim(BaseModel):
    claim_id: str
    source: dict[str, JsonValue]
    customer_name: str
    state: State
    thread_id: str | None
    run_failed: bool
    decision: Decision | None
    sign_off: SignOffRecord | None
    payment: PaymentRecord | None


class ProcessAccepted(BaseModel):
    claim_id: str
    thread_id: str
    state: Literal["in_progress"]


class Text(BaseModel):
    text: str
