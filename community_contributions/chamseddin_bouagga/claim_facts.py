"""Facts that code calculates from a claim, for the Week 1 Day 4 prompt experiment.

Code does the arithmetic and the model does the judgment. Each fact is a plain
calculation on the claim's own fields. No fact decides the claim, and where the
wording needs judgment (which electronics Electronics Plus covers, whether a pair
counts as one item) the code gives the numbers and leaves the judgment to the model.
"""

import json
from datetime import date

FILING_LIMIT_DAYS = 90

# The base per-item limit for each plan, from the Limits table in data/policy_wording_short.md.
# A test checks that these match the wording file.
PER_ITEM_LIMITS = {"economy": 150, "premium": 300, "first": 500}

COMMON = ["filing", "items_total"]

# The calculations each claim type gets
CALCULATIONS = {
    "trip_cancellation": [*COMMON, "before_departure"],
    "trip_interruption": [*COMMON, "during_trip"],
    "trip_delay": [*COMMON, "during_trip"],
    "baggage_delay": [*COMMON, "during_trip"],
    "baggage": [*COMMON, "during_trip", "per_item_limit"],
    "passport": [*COMMON, "during_trip"],
    "emergency_medical": [*COMMON, "during_trip"],
}

FACTS_NOTE = (
    "Code calculated these facts from the claim and the policy record. The arithmetic is correct, "
    "but the facts do not decide the claim: apply the policy wording to them."
)


def _day(text):
    return date.fromisoformat(text)


def filing(claim, policy):
    """The days from the incident to the claim, and whether that is within the filing limit."""
    days = (_day(claim["submitted_on"]) - _day(claim["incident_date"])).days
    return {
        "days_from_incident_to_filing": days,
        "filed_within_90_days": 0 <= days <= FILING_LIMIT_DAYS,
    }


def during_trip(claim, policy):
    """Whether the incident is between the trip's first and last days, both included."""
    trip = policy["trip"]
    incident = _day(claim["incident_date"])
    return {"incident_within_trip_dates": _day(trip["departs_on"]) <= incident <= _day(trip["returns_on"])}


def before_departure(claim, policy):
    """For a cancellation: the days from the purchase to the incident, and from the incident to departure.

    Numbers, not a yes or no: whether an incident on the purchase day or the departure day is covered is a judgment.
    """
    incident = _day(claim["incident_date"])
    return {
        "days_from_purchase_to_incident": (incident - _day(policy["purchased_on"])).days,
        "days_from_incident_to_departure": (_day(policy["trip"]["departs_on"]) - incident).days,
    }


def items_total(claim, policy):
    """The sum of the items, and whether it matches the amount claimed to the cent."""
    total = round(sum(item["amount"] for item in claim["items"]), 2)
    return {
        "items_total": total,
        "items_total_matches_amount_claimed": abs(total - claim["amount_claimed"]) < 0.005,
    }


def per_item_limit(claim, policy):
    """The plan's base per-item limit, and the items above it.

    Electronics Plus is left to the model: it covers some electronics and not others.
    """
    limit = PER_ITEM_LIMITS[policy["plan"]]
    return {
        "base_per_item_limit": limit,
        "items_above_base_per_item_limit": [item["description"] for item in claim["items"] if item["amount"] > limit],
    }


FACT_FUNCTIONS = {
    "filing": filing,
    "during_trip": during_trip,
    "before_departure": before_departure,
    "items_total": items_total,
    "per_item_limit": per_item_limit,
}


def calculate_facts(claim, policy, calculations=None):
    """Run the calculations for this claim. Pass calculations to choose them, or leave it out to use the claim type's."""
    if calculations is None:
        if claim["claim_type"] not in CALCULATIONS:
            raise ValueError(f"No calculations for the claim type {claim['claim_type']!r}")
        calculations = CALCULATIONS[claim["claim_type"]]
    unknown = [name for name in calculations if name not in FACT_FUNCTIONS]
    if unknown:
        raise ValueError(f"Unknown calculations: {unknown}")
    facts = {}
    for name in calculations:
        facts.update(FACT_FUNCTIONS[name](claim, policy))
    return facts


def format_facts(facts):
    """The facts as a section of the user prompt, with the note that they do not decide the claim."""
    return f"# Facts calculated by code\n\n{FACTS_NOTE}\n\n{json.dumps(facts)}\n"
