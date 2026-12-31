"""Stubbed tests for the Jev Decisions wrapper."""

from types import SimpleNamespace

from backend import judge


def test_grade_claim_uses_most_likely_letter_and_passes_server_url(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub-key")
    calls = {}
    grade = SimpleNamespace(
        probabilities={"0": 0.05, "1": 0.1, "2": 0.7, "3": 0.15},
        score=1.95,
    )
    response = SimpleNamespace(
        answers={
            "grade": grade,
            "same_grounds": SimpleNamespace(noul=0.83),
            "same_section": SimpleNamespace(noul=0.72),
        },
        usage=SimpleNamespace(cost=0.031),
    )

    class Decisions:
        def create(self, **kwargs):
            calls["request"] = kwargs
            return response

    class OpenRouter:
        def __init__(self, **kwargs):
            calls["client"] = kwargs
            self.alpha = SimpleNamespace(decisions=Decisions())

    monkeypatch.setattr(judge, "OpenRouter", OpenRouter)
    monkeypatch.setattr(judge, "SERVER_URL", "http://judge.test")

    result = judge.grade_claim(
        {"decision": "approve", "rationale": "Section 3 applies."},
        {"decision": "approve", "reason": "Section 3 applies.", "reference": "3"},
    )

    assert result["letter"] == "B"
    assert result["grade"] == 1.95
    assert result["same_grounds"] == 0.83
    assert result["same_section"] == 0.72
    assert result["judge_cost"] == 0.031
    assert calls["request"]["timeout_ms"] == 10_000
    assert calls["request"]["retries"] is None
    assert calls["request"]["server_url"] == "http://judge.test"
