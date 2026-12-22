"""Masks personal information with Presidio before the agent sees it."""

import json
from functools import cache
from typing import Any

from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig, RecognizerResult

# Dates, places and amounts stay: the agent's checks depend on them. Phone numbers
# are left out because police report numbers read as phone numbers, and the
# agent's tools never return a customer's phone.
ENTITIES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "CREDIT_CARD",
    "IBAN_CODE",
    "US_BANK_NUMBER",
    "US_SSN",
    "US_PASSPORT",
    "IP_ADDRESS",
]
IDS = [r"\b(CLM|CUS|POL|HND)-\d+\b"]


@cache
def analyzer() -> AnalyzerEngine:
    """Return Presidio's analyzer, loaded once because the language model is large."""
    return AnalyzerEngine()


class Masker:
    """Masks one claim's personal details, the same value always as the same token."""

    def __init__(self) -> None:
        self.tokens: dict[str, str] = {}

    def token(self, value: str, entity: str) -> str:
        """Return the token for a value, such as <PERSON_1>, adding it if new."""
        if value not in self.tokens:
            count = sum(t.startswith(f"<{entity}_") for t in self.tokens.values())
            self.tokens[value] = f"<{entity}_{count + 1}>"
        return self.tokens[value]

    def mask_text(self, text: str) -> str:
        """Replace the personal details in one piece of text with tokens."""
        found = analyzer().analyze(
            text=text,
            language="en",
            entities=ENTITIES,
            allow_list=IDS,
            allow_list_match="regex",
        )
        results = [
            RecognizerResult(r.entity_type, r.start, r.end, r.score) for r in found
        ]
        operators = {
            entity: OperatorConfig(
                "custom", {"lambda": lambda value, e=entity: self.token(value, e)}
            )
            for entity in ENTITIES
        }
        return AnonymizerEngine().anonymize(text, results, operators).text

    def mask(self, data: Any) -> Any:
        """Mask every text value in JSON data, leaving its keys and structure."""
        if isinstance(data, str):
            return self.mask_text(data)
        if isinstance(data, dict):
            return {key: self.mask(value) for key, value in data.items()}
        if isinstance(data, list):
            return [self.mask(value) for value in data]
        return data

    def mask_json(self, data: Any) -> str:
        """Mask JSON data and return it as text for the agent."""
        return json.dumps(self.mask(data))

    def unmask(self, text: str) -> str:
        """Put the real values back in place of their tokens."""
        for value, token in self.tokens.items():
            text = text.replace(token, value)
        return text
