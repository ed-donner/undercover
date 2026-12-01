from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import exchange, scoring

USAGE = {
    "thread_id": "t1",
    "started_at": "2026-12-01T12:00:00.000+00:00",
    "finished_at": "2026-12-01T12:00:12.500+00:00",
    "seconds": 12.5,
    "model_calls": 3,
    "input_tokens": 12000,
    "output_tokens": 800,
    "cost_usd": 0.0021788,
}


def decide(client: TestClient, claim_id: str, decision: str, payout: float) -> None:
    client.post(f"/api/claims/{claim_id}/start")
    response = client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "decision": decision,
            "payout": payout,
            "calculation": "",
            "reason": "",
            "policy_section": "",
        },
    )
    assert response.status_code == 200, response.text


def results(client: TestClient) -> dict[str, dict[str, Any]]:
    return {r["claim_id"]: r for r in client.get("/api/results").json()}


def test_usage_is_recorded_with_its_cost_in_euros(client: TestClient):
    recorded = client.post("/api/claims/CLM-1001/usage", json=USAGE).json()
    assert recorded["usd_per_eur"] == 1.0894
    assert recorded["cost_eur"] == pytest.approx(0.002)
    step = client.get("/api/claims/CLM-1001/steps").json()[-1]
    assert step["kind"] == "usage"
    assert step["text"] == (
        "3 model calls, 12,000 tokens in, 800 out, 12.5 seconds, €0.0020"
    )
    assert client.post("/api/claims/CLM-9999/usage", json=USAGE).status_code == 404


def test_the_rate_is_fetched_once_a_day(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    fetches: list[int] = []
    sample = exchange.fetch()
    monkeypatch.setattr(exchange, "fetch", lambda: fetches.append(1) or sample)
    client.post("/api/claims/CLM-1001/usage", json=USAGE)
    client.post("/api/claims/CLM-1002/usage", json=USAGE)
    assert len(fetches) == 1


def test_a_cost_stays_in_dollars_when_the_ecb_is_unreachable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    def unreachable() -> str:
        raise httpx.ConnectError("No network")

    monkeypatch.setattr(exchange, "fetch", unreachable)
    recorded = client.post("/api/claims/CLM-1001/usage", json=USAGE).json()
    assert recorded["cost_eur"] is None
    step = client.get("/api/claims/CLM-1001/steps").json()[-1]
    assert step["text"].endswith("12.5 seconds, $0.0022")
    assert results(client)["CLM-1001"]["cost_eur"] is None

    monkeypatch.setattr(exchange, "fetch", lambda: "<no rates today/>")
    assert exchange.usd_per_eur() is None


def test_results_add_up_every_attempt(client: TestClient):
    client.post("/api/claims/CLM-1001/usage", json=USAGE)
    client.post("/api/claims/CLM-1001/usage", json=USAGE | {"seconds": 7.5})
    result = results(client)["CLM-1001"]
    assert result["attempts"] == 2
    assert result["seconds"] == 20.0
    assert result["input_tokens"] == 24000
    assert result["output_tokens"] == 1600
    assert result["cost_eur"] == pytest.approx(0.004)
    assert result["decision_correct"] is None


def test_decisions_are_scored_against_the_handlers(client: TestClient):
    decide(client, "CLM-1001", "approve", 419.50)
    client.post("/api/claims/CLM-1001/usage", json=USAGE)
    right = results(client)["CLM-1001"]
    assert right["decision_correct"] is True
    assert right["payout_correct"] is True
    assert right["handler_decision"] == "approve"
    assert right["handler_payout"] == 420.0


def test_a_wrong_decision_and_payout(client: TestClient):
    decide(client, "CLM-1001", "decline", 0)
    wrong = results(client)["CLM-1001"]
    assert wrong["decision_correct"] is False
    assert wrong["payout_correct"] is False
    assert wrong["attempts"] == 0
    assert wrong["seconds"] is None


def test_payouts_within_a_dollar_match():
    handler = {"decision": "approve", "payout": 420.0}
    assert scoring.score("approve", 42100, handler)["payout_correct"] is True
    assert scoring.score("approve", 42101, handler)["payout_correct"] is False


def spy_on_reads(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    read: list[Path] = []
    original = Path.read_text

    def spy(self: Path, *args: object, **kwargs: object) -> str:
        read.append(self)
        return original(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", spy)
    return read


def test_the_answer_key_is_read_only_once_a_claim_is_decided(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    read = spy_on_reads(monkeypatch)
    client.post("/api/claims/CLM-1001/start")
    client.post("/api/claims/CLM-1001/usage", json=USAGE)
    client.get("/api/claims/CLM-1001/file")
    client.get("/api/claims")
    client.get("/api/claims/CLM-1001")
    assert results(client)["CLM-1001"]["decision_correct"] is None
    assert not any("evals" in path.parts for path in read)

    decide(client, "CLM-1002", "decline", 0)
    results(client)
    assert any(path == scoring.ANSWER_KEY for path in read)


def test_nothing_the_agent_reads_holds_the_answer_key(client: TestClient):
    decide(client, "CLM-1001", "approve", 420)
    for path in ("/api/claims", "/api/claims/CLM-1001", "/api/claims/CLM-1002/file"):
        text = client.get(path).text
        assert "handler_decision" not in text
        assert "decision_correct" not in text


@pytest.mark.parametrize(
    ("agent", "handler", "expected"),
    [
        (42000, 42000, 1.0),
        (44100, 42000, 0.95),
        (84000, 42000, 0.0),
        (21000, 42000, 0.0),
        (100000, 42000, 0.0),
        (0, 0, 1.0),
        (0, 42000, 0.0),
        (42000, 0, 0.0),
    ],
)
def test_payout_closeness(agent: int, handler: int, expected: float):
    assert scoring.closeness(agent, handler) == pytest.approx(expected)


def test_no_accuracy_before_any_decision(client: TestClient):
    accuracy = client.get("/api/accuracy").json()
    assert accuracy["claims"] == 0
    assert accuracy["overall_accuracy"] is None


def agent_decides(
    client: TestClient, claim_id: str, decision: str, payout: float
) -> None:
    """A decision made in an agent run, which records the attempt's usage."""
    decide(client, claim_id, decision, payout)
    client.post(f"/api/claims/{claim_id}/usage", json=USAGE)


def test_accuracy_when_the_agent_matches_the_handlers(client: TestClient):
    agent_decides(client, "CLM-1001", "approve", 420)
    agent_decides(client, "CLM-1013", "decline", 0)
    assert client.get("/api/accuracy").json() == {
        "claims": 2,
        "decisions_right": 2,
        "decision_accuracy": 1.0,
        "agent_total": 420.0,
        "handler_total": 420.0,
        "payout_accuracy": 1.0,
        "overall_accuracy": 1.0,
    }


def test_accuracy_averages_decisions_and_the_payout_total(client: TestClient):
    agent_decides(client, "CLM-1001", "approve", 399)
    agent_decides(client, "CLM-1013", "approve", 42)
    accuracy = client.get("/api/accuracy").json()
    assert accuracy["decisions_right"] == 1
    assert accuracy["decision_accuracy"] == 0.5
    assert accuracy["agent_total"] == 441.0
    assert accuracy["handler_total"] == 420.0
    assert accuracy["payout_accuracy"] == pytest.approx(0.95)
    assert accuracy["overall_accuracy"] == pytest.approx(0.725)


def test_only_decisions_from_agent_runs_count(client: TestClient):
    agent_decides(client, "CLM-1001", "approve", 420)
    decide(client, "CLM-1013", "approve", 42)
    accuracy = client.get("/api/accuracy").json()
    assert accuracy["claims"] == 1
    assert accuracy["overall_accuracy"] == 1.0
