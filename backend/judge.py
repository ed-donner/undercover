"""Judge evaluation explanations against their private handler references."""

import os
from typing import Protocol, cast

from openrouter import OpenRouter

MODEL = "typesafe/jev-1.13"
SERVER_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai")
GRADES = ["F", "C", "B", "A"]
QUESTIONS = {
    "grade": {
        "type": "score",
        "instructions": (
            "An expert handler decided the claim and gave handler.reason, "
            "resting on handler.reference. Grade how well agent.rationale "
            "explains the same decision."
        ),
        "criteria": [
            "F: Different grounds from the handler's reason, or it contradicts "
            "the handler's reason",
            "C: Partly the same grounds; a ground or section is missing or an "
            "unsupported ground is added",
            "B: The same grounds and the same policy section as the handler's reason",
            "A: The same grounds and section, clearly expressed with the figures "
            "and without jargon",
        ],
    },
    "same_grounds": {
        "type": "noul",
        "instructions": "agent.rationale gives the same main grounds as handler.reason",
    },
    "same_section": {
        "type": "noul",
        "instructions": (
            "agent.rationale refers to the same policy section as handler.reference"
        ),
    },
}


class ScoreAnswer(Protocol):
    """Typed score answer returned by Jev's Decisions endpoint."""

    probabilities: dict[str, float]
    score: float


class NoulAnswer(Protocol):
    """Typed yes/no answer returned by Jev."""

    noul: float


class DecisionAnswers(Protocol):
    """The judge's named response fields."""

    def __getitem__(self, key: str) -> object: ...


class DecisionUsage(Protocol):
    """OpenRouter cost metadata for the Decisions response."""

    cost: float


class DecisionResponse(Protocol):
    """Relevant subset of the SDK response shape."""

    answers: DecisionAnswers
    usage: DecisionUsage


def grade_claim(agent: dict, handler: dict) -> dict:
    """Ask Jev to grade one claim explanation and return its probabilities and cost."""
    client = OpenRouter(api_key=os.environ["OPENROUTER_API_KEY"])
    response = cast(
        DecisionResponse,
        client.alpha.decisions.create(
            model=MODEL,
            state={"handler": handler, "agent": agent},
            questions=QUESTIONS,
            server_url=SERVER_URL,
            timeout_ms=10_000,
            retries=None,
        ),
    )
    answers = response.answers
    grade = cast(ScoreAnswer, answers["grade"])
    probabilities = grade.probabilities
    most_likely = max(probabilities, key=lambda level: probabilities[level])
    grounds = cast(NoulAnswer, answers["same_grounds"])
    section = cast(NoulAnswer, answers["same_section"])
    return {
        "grade": grade.score,
        "letter": GRADES[int(most_likely)],
        "grade_probabilities": probabilities,
        "same_grounds": grounds.noul,
        "same_section": section.noul,
        "judge_cost": response.usage.cost,
    }
