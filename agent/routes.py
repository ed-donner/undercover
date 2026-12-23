"""The claim agent's two routes to its tools and payment."""

from enum import StrEnum
from typing import Any, Protocol, runtime_checkable


class Target(StrEnum):
    """The service that owns an operation."""

    APP = "undercover-app"
    CONTEXT = "undercover-context"


@runtime_checkable
class Route(Protocol):
    """How a claim agent calls app and context operations."""

    def call(self, target: Target, operation: str, inputs: dict[str, Any]) -> Any:
        """Call an operation and return its JSON answer."""
        ...

    def name(self, target: Target, operation: str) -> str:
        """Name an operation as this route names it."""
        ...


class GatewayRefused(Exception):
    """The AgentCore Gateway refused an operation."""

    @property
    def answer(self) -> str:
        """Return the refusal text shown to the claim agent."""
        return f"Refused by the Gateway: {self}"
