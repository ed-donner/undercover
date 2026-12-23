"""UnderCover's payout calculations."""

from math import ceil, inf
from typing import Literal, TypedDict

from pydantic import BaseModel, Field

PLANS: dict[str, dict] = {}
DEDUCTIBLE_BENEFITS: list[str] = []
LIMITS = {"electronics_plus": 1200.0}
CASH_LIMIT = 100.0
HOTEL_NIGHT_LIMIT = 350.0
MEALS_PER_TRAVELER_PER_DAY = 35.0


def configure_plans(rules: dict) -> None:
    """Install plan rules loaded by app seeding or from the app database."""
    PLANS.clear()
    PLANS.update({plan["plan"]: plan for plan in rules["plans"]})
    DEDUCTIBLE_BENEFITS.clear()
    DEDUCTIBLE_BENEFITS.extend(rules["deductible_applies_to"])
    electronics_plus = next(
        item for item in rules["add_ons"] if item["add_on"] == "electronics_plus"
    )
    LIMITS["electronics_plus"] = electronics_plus["electronics_per_item_limit"]


Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]
BENEFIT_MAXIMUM = {
    "trip_cancellation": "trip_cancellation_max",
    "trip_interruption": "trip_cancellation_max",
    "trip_delay": "trip_delay_max",
    "baggage_delay": "baggage_delay_max",
    "baggage": "baggage_max",
    "passport": "passport_max",
    "emergency_medical": "emergency_medical_max",
}


class Line(BaseModel):
    """One covered item or expense on a claim."""

    description: str
    amount: float
    quantity: int = Field(default=1, ge=1)
    kind: Literal[
        "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
    ]
    nights: int = 0
    hours: float = 0


class Step(TypedDict):
    step: str
    amount: float


class Payout(TypedDict):
    calculation: list[Step]
    payout: float
    needs_sign_off: bool


def _step(description: str, amount: float) -> Step:
    """Create a calculation step rounded to cents."""
    return {"step": description, "amount": round(amount, 2)}


def _line_limit(line: Line, policy: dict) -> float:
    """Return a line-specific plan limit."""
    plan = PLANS[policy["plan"]]
    travelers = len(policy["travelers"])
    match line.kind:
        case "item":
            return plan["per_item_limit"] * line.quantity
        case "electronics":
            each = (
                LIMITS["electronics_plus"]
                if "electronics_plus" in policy["add_ons"]
                else plan["per_item_limit"]
            )
            return each * line.quantity
        case "hotel":
            return HOTEL_NIGHT_LIMIT * ceil(travelers / 2) * line.nights
        case "meals_without_receipts":
            return MEALS_PER_TRAVELER_PER_DAY * travelers * ceil(line.hours / 24)
        case _:
            return inf


def work_out_payout(
    policy: dict,
    benefit: Benefit,
    lines: list[Line],
    paid_by_others: float,
    approval_limit: float,
) -> Payout:
    """Calculate an approved claim's payout under UnderCover's rules."""
    calculation = [
        _step(f"{line.description}, limited to ${limit:,.2f}", limit)
        if line.amount > (limit := _line_limit(line, policy))
        else _step(line.description, line.amount)
        for line in lines
        if line.kind != "cash"
    ]
    cash = sum(line.amount for line in lines if line.kind == "cash")
    if cash:
        calculation.append(
            _step(f"Cash, up to ${CASH_LIMIT:,.0f} in all", min(cash, CASH_LIMIT))
        )
    total = sum(item["amount"] for item in calculation)
    if paid_by_others:
        calculation.append(
            _step("Less what others have paid or refunded", -paid_by_others)
        )
        total -= paid_by_others
    if benefit in DEDUCTIBLE_BENEFITS and total > 0:
        deductible = min(PLANS[policy["plan"]]["deductible"], total)
        if deductible:
            calculation.append(_step("Less the deductible", -deductible))
            total -= deductible
    maximum = PLANS[policy["plan"]][BENEFIT_MAXIMUM[benefit]]
    if benefit in ("trip_cancellation", "trip_interruption"):
        maximum = min(maximum, policy["trip"]["trip_cost"])
    if total > maximum:
        calculation.append(
            _step(
                f"Less the amount over the maximum of ${maximum:,.0f}", maximum - total
            )
        )
        total = maximum
    if total < 0:
        calculation.append(_step("Nothing is left to pay", -total))
        total = 0
    payout = round(total, 2)
    return {
        "calculation": calculation,
        "payout": payout,
        "needs_sign_off": payout > approval_limit,
    }
