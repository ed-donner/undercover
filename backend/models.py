"""The bodies the API accepts."""

from typing import Literal

from pydantic import BaseModel, Field


class Decision(BaseModel):
    """The agent's decision on a claim."""

    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    explanation: str
    policy_section: str


class Step(BaseModel):
    """One thing the agent did while working a claim."""

    kind: Literal["tool", "read", "reply", "error"]
    text: str


class Release(BaseModel):
    """Why the agent could not finish a claim."""

    reason: str


class RunStart(BaseModel):
    """The most claims a run may work."""

    cap: int = Field(ge=1)


class Todo(BaseModel):
    """One item on the agent's to-do list."""

    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


class Todos(BaseModel):
    """The agent's whole to-do list."""

    todos: list[Todo]


class RunFinish(BaseModel):
    """The agent's summary of a run for the handlers."""

    summary: str


class SignOff(BaseModel):
    """A handler's sign-off of a payout over the approval limit."""

    handler_id: str


class Payment(BaseModel):
    """A payment of a claim's payout."""

    amount: float
