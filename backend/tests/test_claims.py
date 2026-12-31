"""Tests for claims data and payment controls."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from importlib import import_module
from typing import Literal

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.pool import QueuePool

from backend import auth, main
from backend.database import create_database
from backend.payout import Line, work_out_payout
from backend.tests.claim_helpers import (
    calculate_matching_payout as record_matching_payout,
)
from backend.tests.claim_helpers import (
    submit_decision as submit_complete_decision,
)

TEST_API_KEY = "test-undercover-api-key-for-agent-calls"
client = TestClient(main.app, headers={"X-API-Key": TEST_API_KEY})
get_handler = main.get_handler
AUTH_HANDLER = {
    "handler_id": "HND-01",
    "name": "Dana Whitfield",
    "email": "dana.whitfield@undercover.example",
    "can_approve_over_limit": True,
}
MARCUS_EMAIL = "marcus.oyelaran@undercover.example"
MARCUS_HANDLER = {
    "handler_id": "HND-02",
    "name": "Marcus Oyelaran",
    "email": MARCUS_EMAIL,
    "can_approve_over_limit": False,
}


@pytest.fixture(autouse=True)
def reset_data(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_API_KEY)
    main.app.dependency_overrides[get_handler] = lambda: AUTH_HANDLER
    main.seed()
    yield
    main.app.dependency_overrides.clear()


def test_api_key_and_shared_read_authentication(monkeypatch):
    assert (
        client.post("/api/claims/CLM-1001/start", headers={"X-API-Key": ""}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/claims/CLM-1001/start", headers={"X-API-Key": "wrong-key"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/claims/CLM-1001/start", headers={"X-API-Key": TEST_API_KEY}
        ).status_code
        == 200
    )
    assert (
        client.get("/api/claims", headers={"X-API-Key": TEST_API_KEY}).status_code
        == 200
    )

    main.app.dependency_overrides.pop(get_handler)
    assert client.get("/api/claims", headers={"X-API-Key": ""}).status_code == 401
    assert (
        client.post(
            "/api/dispatch",
            json={"concurrency": 3},
            headers={"X-API-Key": TEST_API_KEY},
        ).status_code
        == 401
    )
    handler_token = f"Bearer {AUTH_HANDLER['email']}"
    monkeypatch.setattr(
        main, "verify_supabase_token", lambda _token: AUTH_HANDLER["email"]
    )
    assert (
        client.get(
            "/api/claims",
            headers={"X-API-Key": "", "Authorization": handler_token},
        ).status_code
        == 200
    )


def test_agent_openapi_document_contains_only_the_six_agent_operations():
    document = client.get("/api/agent/openapi.json").json()
    operations = {
        operation["operationId"]: operation
        for path_item in document["paths"].values()
        for method, operation in path_item.items()
        if method in {"get", "post", "put", "patch", "delete"}
    }
    assert set(operations) == main.AGENT_OPERATION_IDS
    assert "servers" not in document
    assert "X-API-Key" not in json.dumps(document)
    expected_descriptions = {
        "get_claim": "Read the claim and its policy context.",
        "get_policy": "Read a policy and its plan.",
        "get_claim_history": "Read a customer's name, tenure and earlier claims.",
        "calculate_payout": "Calculate the payout for the claim in the current review.",
        "record_decision": "Record a final claim decision.",
        "pay_claim": "Record a claim payment after eligibility checks.",
    }
    assert {
        operation_id: operation["description"]
        for operation_id, operation in operations.items()
    } == expected_descriptions
    assert all(
        parameter["name"].lower() != "x-api-key"
        for operation in operations.values()
        for parameter in operation.get("parameters", [])
    )


def test_agent_openapi_document_accepts_either_key_or_handler():
    main.app.dependency_overrides.pop(get_handler)
    assert (
        client.get("/api/agent/openapi.json", headers={"X-API-Key": ""}).status_code
        == 401
    )

    main.app.dependency_overrides[get_handler] = lambda: AUTH_HANDLER
    handler_client = TestClient(main.app)
    assert handler_client.get("/api/agent/openapi.json").status_code == 200


def test_backend_without_api_key_starts_and_refuses_agent_routes(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API_KEY", raising=False)
    assert client.get("/api/health").status_code == 200
    assert (
        client.get("/api/claims", headers={"X-API-Key": TEST_API_KEY}).status_code
        == 200
    )
    assert (
        client.post(
            "/api/claims/CLM-1001/start", headers={"X-API-Key": TEST_API_KEY}
        ).status_code
        == 401
    )


def calculate_matching_payout(claim_id: str, payout: float) -> dict:
    """Record a matching calculation through the shared test helper."""
    return record_matching_payout(client, claim_id, payout)


def submit_decision(claim_id: str, decision: str, payout: float) -> dict:
    """Submit a complete section-14 decision using the shared helper."""
    return submit_complete_decision(client, claim_id, decision, payout)


def decide(claim_id: str, decision: str, payout: float) -> dict:
    assert client.post(f"/api/claims/{claim_id}/start").status_code == 200
    return submit_decision(claim_id, decision, payout)


def test_health_queue_and_claim_context():
    assert client.get("/api/health").json() == {"status": "ok"}
    queue = client.get("/api/claims").json()
    assert len(queue) == 26
    assert any(claim["claim_id"] == "CLM-1901" for claim in queue)
    detail = client.get("/api/claims/CLM-1001").json()
    assert detail["policy"]["policy_id"] == "POL-2001"
    assert detail["customer"]["previous_claims"]
    assert "policy_wording" not in detail
    assert detail["decision"] is None


def test_claim_activity_records_typed_lookup_and_provenance():
    entry = {
        "kind": "lookup",
        "name": "undercover-context___read_section",
        "message": "Claims manual section 14.",
        "details": {"document": "claims_manual", "number": 14},
        "sources": [
            {
                "file": "claims_manual.md",
                "system": "Claims operations",
                "owner": "Claims Operations",
                "reviewed": "2026-08-01",
            }
        ],
    }
    assert client.post("/api/claims/CLM-1001/activity", json=entry).status_code == 409
    client.post("/api/claims/CLM-1001/start").raise_for_status()
    response = client.post("/api/claims/CLM-1001/activity", json=entry)

    assert response.status_code == 200
    assert response.json()["activity"][-1] == entry


def test_security_claim_is_seeded_with_context_but_not_in_evaluation_sets():
    claim = client.get("/api/claims/CLM-1901").json()
    assert claim["policy"]["policy_id"] == "POL-2901"
    assert claim["customer"]["customer_id"] == "CUS-3901"
    assert claim["decision"] is None
    for dataset in ("queue", "held_out"):
        created = client.post(
            "/api/evaluations/create",
            json={"dataset": dataset, "size": "tiny", "concurrency": 3},
        )
        assert created.status_code == 200
        evaluation_id = created.json()["run_id"]
        copies = client.get(f"/api/evaluations/{evaluation_id}/claims").json()
        assert len(copies) == 5
        assert all(copy["claim_id"] != "CLM-1901" for copy in copies)
        client.post(
            f"/api/runs/{evaluation_id}/complete", json={"message": "Finished."}
        ).raise_for_status()


def test_payout_operation_uses_company_limit_and_plan_rules():
    response = client.post(
        "/api/payout",
        json={
            "policy_id": "POL-2001",
            "benefit": "trip_delay",
            "lines": [
                {"description": "Hotel", "amount": 1200, "kind": "hotel", "nights": 1}
            ],
            "paid_by_others": 0,
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["payout"] <= 1000
    assert result["needs_sign_off"] is False
    assert result["calculation"]


def test_database_configuration_uses_sqlite_or_four_connection_postgres_pool(
    monkeypatch,
):
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    sqlite = create_database("sqlite:///:memory:")
    assert sqlite.engine.dialect.name == "sqlite"
    postgres = create_database(
        "postgresql+psycopg://user:password@example.invalid/db",
        initialize_schema=False,
    )
    assert postgres.engine.dialect.name == "postgresql"
    assert isinstance(postgres.engine.pool, QueuePool)
    assert postgres.engine.pool.size() == 4
    assert postgres.engine.pool._max_overflow == 0
    postgres.engine.dispose()


def test_database_transaction_commits_together_and_rolls_back_on_error():
    database = create_database("sqlite:///:memory:")
    database.execute("CREATE TABLE transaction_check (id INTEGER PRIMARY KEY)")
    with database.transaction() as transaction:
        transaction.execute("INSERT INTO transaction_check VALUES (?)", (1,))
    assert database.execute("SELECT id FROM transaction_check").fetchone() == {"id": 1}

    def insert_then_fail():
        with database.transaction() as transaction:
            transaction.execute("INSERT INTO transaction_check VALUES (?)", (2,))
            raise RuntimeError("roll this transaction back")

    with pytest.raises(RuntimeError):
        insert_then_fail()
    assert list(database.execute("SELECT id FROM transaction_check")) == [{"id": 1}]
    database.engine.dispose()


def test_backend_entrypoint_loads_environment_and_starts_server(monkeypatch):
    entrypoint = import_module("backend.__main__")
    calls = []
    monkeypatch.setattr(
        entrypoint, "load_dotenv", lambda **kwargs: calls.append(kwargs)
    )
    monkeypatch.setattr(
        entrypoint.uvicorn, "run", lambda *args, **kwargs: calls.append(kwargs)
    )
    entrypoint.main()
    assert calls[0] == {"override": True}
    assert calls[1]["port"] == 8000


def test_reseeding_restores_operational_claims_and_clears_runs():
    client.post("/api/claims/CLM-1001/start")
    client.post("/api/runs", json={"items": [], "concurrency": 3})
    main.seed()
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["attempts"] == 0
    assert client.get("/api/runs/current").json() is None
    assert "evals" not in repr(client.get("/api/claims").json()).lower()


def test_configuration_and_recipe_seed_version_one_and_agent_read_is_private():
    configuration = client.get("/api/configuration/current").json()
    assert configuration["version"] == 1
    assert configuration["model"] == "openai/gpt-6-luna"
    assert configuration["reasoning_effort"] == "low"
    assert "scores" not in configuration
    assert "held_out_scores" not in configuration
    assert "decision" not in configuration
    assert "screening_model" not in configuration
    assert main.current_recipe()["version"] == 1
    settings = client.get("/api/settings").json()
    assert settings["approval_limit"] == 1000
    assert settings["evaluation_concurrency"] == 25


def test_recipe_history_is_authenticated_and_shows_unified_changes():
    first = client.get("/api/recipes")
    assert first.status_code == 200
    assert first.json()["current_version"] == 1
    assert first.json()["versions"][0]["diff"].startswith("--- ")

    second_recipe = {
        "version": 2,
        "recipe": "Review misses carefully.\nUse read_results.",
        "reason": "Focus on claims the agent missed.",
        "approved_by": "Dana Whitfield",
    }
    main.DB.execute(
        "INSERT INTO recipe_versions VALUES (?, ?)",
        (2, json.dumps(second_recipe)),
    )
    main.DB.execute("UPDATE recipe_state SET current_version = 2 WHERE id = 1")
    history = client.get("/api/recipes").json()
    assert history["current_version"] == 2
    assert len(history["versions"]) == 2
    assert "+Use read_results." in history["versions"][1]["diff"]

    main.app.dependency_overrides.pop(get_handler)
    try:
        assert client.get("/api/recipes").status_code == 401
    finally:
        main.app.dependency_overrides[get_handler] = lambda: AUTH_HANDLER


def test_dispatch_and_evaluation_snapshots_record_configuration_version():
    dispatch = client.post(
        "/api/runs",
        json={"items": [], "concurrency": 2},
    ).json()
    assert dispatch["configuration_version"] == 1
    assert dispatch["configuration"]["version"] == 1
    client.post(f"/api/runs/{dispatch['run_id']}/complete", json={"message": "done"})
    evaluation = client.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 2},
    )
    assert evaluation.status_code == 200
    run = client.get(f"/api/runs/{evaluation.json()['run_id']}").json()
    assert run["configuration_version"] == 1
    assert run["configuration"]["version"] == 1


def test_settings_are_audited_and_new_limit_applies_to_later_decisions():
    payload = {
        "approval_limit": 1500,
        "objectives": {"accuracy": 0.6, "grade": 1.0},
        "noise": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 0.15,
            "seconds_per_claim": 0.15,
        },
        "tolerance": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 1.0,
            "seconds_per_claim": 0.25,
        },
        "round_spend_limit": 0.5,
        "evaluation_concurrency": 25,
    }
    updated = client.put("/api/settings", json=payload)
    assert updated.status_code == 200
    assert updated.json()["approval_limit"] == 1500
    assert updated.json()["changed_by"] == "Dana Whitfield"
    assert updated.json()["changed_at"]
    assert (
        client.get("/api/settings/history").json()[0]["changed_by"] == "Dana Whitfield"
    )
    decide("CLM-1001", "approve", 1200)
    decision = client.get("/api/claims/CLM-1001").json()
    assert decision["approval_limit"] == 1500
    assert decision["status"] == "in_progress"


def test_only_senior_handlers_can_change_settings():
    main.app.dependency_overrides[get_handler] = lambda: {
        **AUTH_HANDLER,
        "can_approve_over_limit": False,
    }
    payload = {
        "approval_limit": 900,
        "objectives": {"accuracy": 0.6, "grade": 1.0},
        "noise": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 0.15,
            "seconds_per_claim": 0.15,
        },
        "tolerance": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 1.0,
            "seconds_per_claim": 0.25,
        },
        "round_spend_limit": 0.5,
        "evaluation_concurrency": 25,
    }
    assert client.put("/api/settings", json=payload).status_code == 403


def test_evaluation_grades_undecided_claims_as_f_without_calling_judge(monkeypatch):
    created = client.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    ).json()
    calls = []
    monkeypatch.setattr(main.judge, "grade_claim", lambda *_args: calls.append(True))
    main.grade_evaluation(created["run_id"])
    scored = client.get(f"/api/evaluations/{created['run_id']}").json()
    assert calls == []
    assert all(comparison["grade"] == 0 for comparison in scored["claims"])
    assert all(comparison["letter"] == "F" for comparison in scored["claims"])
    assert scored["metrics"]["grade"] == 0


def test_evaluation_judge_scores_and_cost_are_reported_separately(monkeypatch):
    created = client.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    ).json()
    copies = client.get(f"/api/evaluations/{created['run_id']}/claims").json()
    claim_id = copies[0]["claim_id"]
    client.post(f"/api/claims/{claim_id}/start")
    submit_decision(claim_id, "decline", 0)
    seen = []

    def stub_judge(agent_answer, handler_answer):
        seen.append((agent_answer, handler_answer))
        return {
            "grade": 2.25,
            "letter": "B",
            "grade_probabilities": {"B": 0.8},
            "same_grounds": 0.9,
            "same_section": 0.75,
            "judge_cost": 0.04,
        }

    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "stand-in")
    monkeypatch.setattr(main.judge, "grade_claim", stub_judge)
    main.grade_evaluation(created["run_id"])
    scored = client.get(f"/api/evaluations/{created['run_id']}").json()
    compared = next(
        item for item in scored["claims"] if item["claim"]["claim_id"] == claim_id
    )
    assert compared["grade"] == 2.25
    assert compared["letter"] == "B"
    assert compared["same_grounds"] == 0.9
    assert compared["same_section"] == 0.75
    assert scored["metrics"]["judge_cost"] == 0.04
    assert seen[0][1]["reason"]
    assert seen[0][1]["reference"]


def test_evaluation_judge_failures_are_ungraded_and_excluded(monkeypatch):
    created = client.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    ).json()
    copies = client.get(f"/api/evaluations/{created['run_id']}/claims").json()
    claim_id = copies[0]["claim_id"]
    client.post(f"/api/claims/{claim_id}/start")
    submit_decision(claim_id, "decline", 0)
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "stand-in")
    monkeypatch.setattr(
        main.judge,
        "grade_claim",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("stubbed failure")),
    )
    main.grade_evaluation(created["run_id"])
    scored = client.get(f"/api/evaluations/{created['run_id']}").json()
    graded_claim = next(
        item for item in scored["claims"] if item["claim"]["claim_id"] == claim_id
    )
    assert graded_claim["grade"] is None
    assert graded_claim["letter"] is None
    assert scored["metrics"]["grade"] == 0


def test_startup_seed_does_not_overwrite_persisted_claims_or_runs():
    client.post("/api/claims/CLM-1001/start")
    run = client.post("/api/runs", json={"items": [], "concurrency": 3}).json()
    main.seed(reset=False)
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"
    assert client.get("/api/runs/current").json()["run_id"] == run["run_id"]


def test_payout_rules_cover_line_limits_refunds_deductibles_and_signoff():
    policy = main.POLICIES["POL-2001"]
    result = work_out_payout(
        policy,
        "baggage",
        [
            Line(description="Cash", amount=300, kind="cash"),
            Line(description="Bag", amount=800, kind="item", quantity=2),
            Line(description="Hotel", amount=500, kind="hotel", nights=2),
            Line(
                description="Meals", amount=200, kind="meals_without_receipts", hours=25
            ),
            Line(description="Phone", amount=500, kind="electronics"),
        ],
        paid_by_others=100,
        approval_limit=1000,
    )
    assert result["calculation"]
    assert result["payout"] >= 0
    assert result["needs_sign_off"] is (result["payout"] > 1000)


def test_states_decision_and_signoff():
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"
    assert client.post("/api/claims/CLM-1001/start").json()["status"] == "in_progress"
    assert (
        client.post(
            "/api/claims/CLM-1001/progress", json={"message": "Checked section 3."}
        ).status_code
        == 200
    )
    result = submit_decision("CLM-1001", "approve", 1200)
    assert result["status"] == "waiting_for_signoff"
    assert (
        client.post("/api/claims/CLM-1001/signoff", json={"handler": "Dana"}).json()[
            "status"
        ]
        == "decided"
    )


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("reason", "reason"),
        ("section", "section"),
        ("decided_by", "decision maker"),
    ],
)
def test_section14_requires_a_reason_section_and_maker_before_claim_lookup(
    monkeypatch, field, message
):
    payload = {
        "decision": "decline",
        "payout": 0,
        "reason": "Section 5 excludes the event. The records support that outcome.",
        "section": "Policy wording section 5",
        "decided_by": "Backend test",
    }
    payload[field] = "  "
    monkeypatch.setattr(
        main, "get_claim", lambda _claim_id: pytest.fail("Claim lookup must not run")
    )
    response = client.post("/api/claims/UNKNOWN/decision", json=payload)
    assert response.status_code == 422
    assert "section 14" in response.text.lower()
    assert message in response.text.lower()


@pytest.mark.parametrize(
    ("decision", "payout", "message"),
    [
        ("approve", 0, "above zero"),
        ("decline", 1, "zero payout"),
        ("refer", 1, "zero payout"),
    ],
)
def test_section14_rejects_zero_approvals_and_paid_nonapprovals(
    decision, payout, message
):
    response = client.post(
        "/api/claims/UNKNOWN/decision",
        json={
            "decision": decision,
            "payout": payout,
            "reason": "Section 5 supports this outcome. The file records the facts.",
            "section": "Policy wording section 5",
            "decided_by": "Backend test",
        },
    )
    assert response.status_code == 422
    assert "section 14" in response.text.lower()
    assert message in response.text.lower()


def test_section14_requires_a_current_matching_calculation_for_approval():
    client.post("/api/claims/CLM-1001/start").raise_for_status()
    payload = {
        "decision": "approve",
        "payout": 400,
        "section": "Policy wording section 3",
        "reason": "Section 3 covers the expense. The receipt supports the amount.",
        "decided_by": "Backend test",
    }
    missing = client.post("/api/claims/CLM-1001/decision", json=payload)
    assert missing.status_code == 422
    assert "section 14" in missing.text.lower()
    assert "current-attempt payout calculation" in missing.text.lower()

    calculate_matching_payout("CLM-1001", 400)
    payload["payout"] = 401
    mismatch = client.post("/api/claims/CLM-1001/decision", json=payload)
    assert mismatch.status_code == 422
    assert "section 14" in mismatch.text.lower()
    assert "match the calculation" in mismatch.text.lower()


def test_complete_decision_keeps_calculation_actor_time_and_manual_version():
    decision = decide("CLM-1001", "approve", 400)
    record = decision["decision"]
    assert record["payout"] == 400
    assert record["calculation"]
    assert sum(line["amount"] for line in record["calculation"]) == 400
    assert record["section"] == "Policy wording section 3"
    assert record["decided_by"] == "Backend test helper"
    assert record["decided_at"]
    assert record["manual_version"] == "2026.2"
    assert "payout_calculation" not in decision

    declined = decide("CLM-1002", "decline", 0)["decision"]
    assert "calculation" not in declined
    assert declined["decided_by"] == "Backend test helper"
    assert declined["manual_version"] == "2026.2"


def test_calculation_from_an_earlier_attempt_cannot_be_reused():
    client.post("/api/claims/CLM-1001/start").raise_for_status()
    calculate_matching_payout("CLM-1001", 400)
    prior = client.get("/api/claims/CLM-1001").json()["payout_calculation"]
    retried = client.post("/api/claims/CLM-1001/retry", json={"attempt": 1})
    assert retried.status_code == 200
    assert "payout_calculation" not in retried.json()
    payload = {
        "decision": "approve",
        "payout": 400,
        "section": "Policy wording section 3",
        "reason": "Section 3 covers the expense. The receipt supports the amount.",
        "decided_by": "Backend test",
    }
    missing = client.post("/api/claims/CLM-1001/decision", json=payload)
    assert missing.status_code == 422

    claim = retried.json()
    claim["payout_calculation"] = prior
    main.save(claim)
    stale = client.post("/api/claims/CLM-1001/decision", json=payload)
    assert stale.status_code == 422
    assert "current-attempt" in stale.text.lower()


def test_signoff_pays_once_and_warns_when_the_agent_cannot_resume(monkeypatch, caplog):
    decide("CLM-1001", "approve", 1200)
    calls = []

    def unavailable(payload, **_kwargs):
        calls.append(payload)
        raise main.AgentUnavailable("service unavailable")

    monkeypatch.setattr(main, "invoke_agent", unavailable)
    response = client.post("/api/claims/CLM-1001/signoff", json={"handler": "Dana"})
    assert response.status_code == 200
    assert response.json()["signed_off"] is True
    assert response.json()["signed_off_at"]
    assert response.json()["decision"]["signed_off_by"] == "Dana Whitfield"
    assert (
        response.json()["decision"]["signed_off_at"] == response.json()["signed_off_at"]
    )
    assert response.json()["status"] == "decided"
    assert response.json()["paid_amount"] == 1200
    assert response.json()["paid_by"] == "Dana Whitfield"
    assert response.json()["paid_at"]
    second = client.post("/api/claims/CLM-1001/signoff", json={"handler": "Dana"})
    assert second.json() == response.json()
    assert (
        sum(
            "Payment recorded:" in item["message"] for item in second.json()["activity"]
        )
        == 1
    )
    assert len(calls) == 1
    assert calls == [{"operation": "resume_claim", "claim_id": "CLM-1001"}]
    assert "agent did not confirm its resume" in caplog.text


def test_send_back_preserves_decision_and_requires_a_senior_note(monkeypatch):
    decide("CLM-1001", "approve", 1200)
    original = client.get("/api/claims/CLM-1001").json()["decision"]
    monkeypatch.setattr(main, "notify_agent_resume", lambda _claim_id: None)
    sent_back = client.post(
        "/api/claims/CLM-1001/send-back",
        json={"note": "Please check the other carrier's payment."},
    )
    assert sent_back.status_code == 200
    claim = sent_back.json()
    assert claim["status"] == "sent_back"
    assert claim["decision"] is None
    assert claim["sent_back_decisions"] == [
        {
            "decision": original,
            "note": "Please check the other carrier's payment.",
            "sent_back_by": AUTH_HANDLER["name"],
            "sent_back_at": claim["sent_back_decisions"][0]["sent_back_at"],
        }
    ]
    assert claim["sent_back_decisions"][0]["sent_back_at"]
    assert claim["pending_handler_note"]["note"] == (
        "Please check the other carrier's payment."
    )
    assert claim["activity"][-1]["details"]["note"] == (
        "Please check the other carrier's payment."
    )
    assert (
        client.post(
            "/api/claims/CLM-1001/send-back",
            json={"note": "A second review."},
        ).status_code
        == 409
    )


def test_send_back_validates_note_authority_and_claim_state(monkeypatch):
    decide("CLM-1001", "approve", 1200)
    monkeypatch.setattr(main, "notify_agent_resume", lambda _claim_id: None)
    empty = client.post("/api/claims/CLM-1001/send-back", json={"note": "   "})
    assert empty.status_code == 422
    too_long = client.post("/api/claims/CLM-1001/send-back", json={"note": "x" * 1001})
    assert too_long.status_code == 422
    main.app.dependency_overrides[get_handler] = lambda: {
        **AUTH_HANDLER,
        "can_approve_over_limit": False,
    }
    assert (
        client.post(
            "/api/claims/CLM-1001/send-back", json={"note": "Please review."}
        ).status_code
        == 403
    )
    main.app.dependency_overrides[get_handler] = lambda: AUTH_HANDLER
    assert (
        client.post(
            "/api/claims/CLM-1001/send-back", json={"note": "Please review."}
        ).status_code
        == 200
    )
    assert client.post("/api/claims/CLM-1001/signoff").status_code == 409

    evaluation = client.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 3},
    ).json()
    copy_id = evaluation["claim_ids"][0]
    claim = main.get_claim(copy_id)
    claim.update(status="waiting_for_signoff", decision={"decision": "approve"})
    main.save(claim)
    assert (
        client.post(
            f"/api/claims/{copy_id}/send-back", json={"note": "Please review."}
        ).status_code
        == 409
    )


def test_send_back_and_signoff_cannot_both_win(monkeypatch):
    decide("CLM-1001", "approve", 1200)
    monkeypatch.setattr(main, "notify_agent_resume", lambda _claim_id: None)

    def send_back():
        return client.post(
            "/api/claims/CLM-1001/send-back", json={"note": "Check the receipt."}
        )

    def sign_off():
        return client.post("/api/claims/CLM-1001/signoff")

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = [executor.submit(operation) for operation in (send_back, sign_off)]
        results = [future.result() for future in responses]
    assert sorted(response.status_code for response in results) == [200, 409]
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] in {"sent_back", "decided"}
    assert (claim["status"] == "sent_back") == bool(claim.get("sent_back_decisions"))


def test_dispatch_takes_a_sent_back_claim_once(monkeypatch):
    decide("CLM-1001", "approve", 1200)
    monkeypatch.setattr(main, "notify_agent_resume", lambda _claim_id: None)
    claim = client.post(
        "/api/claims/CLM-1001/send-back", json={"note": "Check the receipt."}
    ).json()
    assert claim["status"] == "sent_back"

    def take_claim():
        return client.post("/api/claims/CLM-1001/start")

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _index: take_claim(), range(2)))
    assert sorted(response.status_code for response in results) == [200, 409]
    current = client.get("/api/claims/CLM-1001").json()
    assert current["status"] == "in_progress"
    assert current["pending_handler_note"]["note"] == "Check the receipt."


def test_over_limit_payment_is_refused_before_claim_lookup():
    response = client.post("/api/claims/never-approved/pay", json={"amount": 1000.01})
    assert response.status_code == 403
    assert "$1,000.00" in response.json()["detail"]


def test_dispatch_handoffs_allow_remote_database_startup_time(monkeypatch):
    calls = []

    def accept(payload, **_kwargs):
        calls.append(payload)
        return {"accepted": True, "run_id": "run-live", "status": "in_progress"}

    monkeypatch.setattr(main, "invoke_agent", accept)
    dispatch = main.start_dispatch(main.DispatchStart(concurrency=3), AUTH_HANDLER)
    assert dispatch["status"] == "in_progress"
    assert calls[-1] == {"operation": "work_run", "run_id": dispatch["run_id"]}
    main.complete_run(dispatch["run_id"], main.Progress(message="finished"))

    evaluation = main.start_evaluation(
        main.EvaluationStart(dataset="held_out", size="tiny", concurrency=5),
        AUTH_HANDLER,
    )
    assert evaluation["status"] == "in_progress"
    assert calls[-1] == {"operation": "work_run", "run_id": evaluation["run_id"]}


@pytest.mark.parametrize(
    ("error", "status", "message"),
    [
        (main.AgentRefused("A dispatch is already running"), 409, "already running"),
        (
            main.AgentOutcomeUnknown("still processing"),
            504,
            "reload the page to check its status",
        ),
    ],
)
def test_dispatch_refusal_and_unknown_outcome_keep_handler_responses(
    monkeypatch, error, status, message
):
    def fail(_payload):
        raise error

    monkeypatch.setattr(main, "invoke_agent", fail)
    response = client.post("/api/dispatch", json={"concurrency": 3})
    assert response.status_code == status
    assert message in response.json()["detail"]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("dispatch", "evaluation"),
        ("evaluation", "dispatch"),
        ("dispatch", "round"),
        ("round", "dispatch"),
        ("evaluation", "round"),
        ("round", "evaluation"),
    ],
)
def test_dispatch_evaluation_and_round_share_one_active_slot(
    monkeypatch, first, second
):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )

    def start(kind):
        if kind == "dispatch":
            return main.start_dispatch(main.DispatchStart(concurrency=2), AUTH_HANDLER)
        if kind == "evaluation":
            return main.start_evaluation(
                main.EvaluationStart(dataset="held_out", size="tiny", concurrency=2),
                AUTH_HANDLER,
            )
        return main.start_improvement(AUTH_HANDLER)

    start(first)
    with pytest.raises(main.HTTPException) as refused:
        start(second)
    assert refused.value.status_code == 409


def test_two_simultaneous_dispatch_starts_reserve_only_one_run(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )

    def start(_index):
        try:
            return main.start_dispatch(main.DispatchStart(concurrency=2), AUTH_HANDLER)
        except main.HTTPException as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, range(2)))
    assert sum(isinstance(result, dict) for result in results) == 1
    errors = [result for result in results if isinstance(result, main.HTTPException)]
    assert len(errors) == 1
    assert errors[0].status_code == 409
    assert (
        len(
            [
                json.loads(row["payload"])
                for row in main.DB.execute("SELECT payload FROM runs")
                if json.loads(row["payload"]).get("run_type") == "dispatch"
            ]
        )
        == 1
    )


def test_agent_can_read_work_only_when_the_matching_slot_is_reserved(monkeypatch):
    orphan = main.create_run(main.RunPlan(items=[], concurrency=1))
    with pytest.raises(main.HTTPException) as orphan_error:
        main.read_coordinated_run(orphan["run_id"])
    assert orphan_error.value.status_code == 409

    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    coordinated = main.start_dispatch(main.DispatchStart(concurrency=1), AUTH_HANDLER)
    assert main.read_coordinated_run(coordinated["run_id"])["status"] == "in_progress"
    main.complete_run(coordinated["run_id"], main.Progress(message="done"))

    uncoordinated_round = {
        "round_id": "round-without-lease",
        "status": "starting",
        "history": [],
    }
    main.save_improvement_round(uncoordinated_round)
    with pytest.raises(main.HTTPException) as round_error:
        main.get_coordinated_service_improvement(uncoordinated_round["round_id"])
    assert round_error.value.status_code == 409


def test_start_recovers_only_expired_work_and_keeps_exact_reason(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    old = main.start_dispatch(main.DispatchStart(concurrency=2), AUTH_HANDLER)
    expired = (datetime.now(UTC) - timedelta(minutes=6)).isoformat()
    main.DB.execute(
        "UPDATE work_coordination SET heartbeat_at = ? WHERE id = 1", (expired,)
    )

    new = main.start_evaluation(
        main.EvaluationStart(dataset="held_out", size="tiny", concurrency=2),
        AUTH_HANDLER,
    )
    stopped = main.get_run(old["run_id"])
    assert stopped is not None
    assert stopped["status"] == "stopped"
    assert stopped["stop_reason"] == "The agent stopped answering"
    coordination = main.DB.execute(
        "SELECT active_id FROM work_coordination WHERE id = 1"
    ).fetchone()
    assert coordination is not None
    assert coordination["active_id"] == new["run_id"]


@pytest.mark.parametrize(
    ("failure", "expected_status", "active"),
    [
        (main.AgentRefused("Run is not running"), "stopped", False),
        (main.AgentOutcomeUnknown("request timed out"), "in_progress", True),
    ],
)
def test_run_creation_failure_stops_only_definite_nonacceptance(
    monkeypatch, failure, expected_status, active
):
    def fail(*_args, **_kwargs):
        raise failure

    monkeypatch.setattr(main, "invoke_agent", fail)
    with pytest.raises(main.HTTPException):
        main.start_dispatch(main.DispatchStart(concurrency=2), AUTH_HANDLER)
    row = main.DB.execute("SELECT payload FROM runs").fetchone()
    assert row is not None
    run = json.loads(row["payload"])
    assert run["status"] == expected_status
    coordination = main.DB.execute(
        "SELECT active_id FROM work_coordination WHERE id = 1"
    ).fetchone()
    assert coordination is not None
    assert bool(coordination["active_id"]) is active


def test_resume_claim_lease_is_independent_from_dispatch(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    claim = main.get_claim("CLM-1001")
    claim.update(status="sent_back", signed_off=False, paid_amount=None)
    main.save(claim)
    main.start_claim_resume("CLM-1001")
    main.heartbeat_claim_resume("CLM-1001")
    run = main.start_dispatch(main.DispatchStart(concurrency=2), AUTH_HANDLER)
    assert "CLM-1001" not in {item["claim_id"] for item in run["items"]}
    assert main.get_claim("CLM-1001")["resume_heartbeat_at"]


def test_only_one_concurrent_resume_claim_takes_the_lease():
    claim = main.get_claim("CLM-1001")
    claim.update(status="decided", signed_off=True, paid_amount=1200)
    main.save(claim)

    def start(_index):
        try:
            return main.start_claim_resume("CLM-1001")
        except main.HTTPException as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, range(2)))
    assert sum(isinstance(result, dict) for result in results) == 1
    errors = [result for result in results if isinstance(result, main.HTTPException)]
    assert len(errors) == 1
    assert errors[0].status_code == 409


def test_stale_claim_resume_lease_is_recovered_with_stop_activity():
    claim = main.get_claim("CLM-1001")
    claim.update(status="decided", signed_off=True, paid_amount=1200)
    claim["resume_started_at"] = (datetime.now(UTC) - timedelta(minutes=6)).isoformat()
    claim["resume_heartbeat_at"] = claim["resume_started_at"]
    main.save(claim)

    resumed = main.start_claim_resume("CLM-1001")
    assert resumed["resume_heartbeat_at"]
    assert any(
        "The agent stopped answering" in item.get("message", "")
        for item in resumed["activity"]
    )


def test_heartbeat_refreshes_the_active_run_lease(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    run = main.start_dispatch(main.DispatchStart(concurrency=2), AUTH_HANDLER)
    previous_row = main.DB.execute(
        "SELECT heartbeat_at FROM work_coordination WHERE id = 1"
    ).fetchone()
    assert previous_row is not None
    main.heartbeat_run(run["run_id"])
    current_row = main.DB.execute(
        "SELECT heartbeat_at FROM work_coordination WHERE id = 1"
    ).fetchone()
    assert current_row is not None
    previous = previous_row["heartbeat_at"]
    current = current_row["heartbeat_at"]
    assert datetime.fromisoformat(current) >= datetime.fromisoformat(previous)


def test_round_start_definite_refusal_stops_its_record_and_releases_slot(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise main.AgentRefused("round closed")

    monkeypatch.setattr(main, "invoke_agent", refuse)
    with pytest.raises(main.HTTPException):
        main.start_improvement(AUTH_HANDLER)
    row = main.DB.execute("SELECT payload FROM improvement_rounds").fetchone()
    assert row is not None
    round_record = json.loads(row["payload"])
    assert round_record["status"] == "stopped"
    coordination = main.DB.execute(
        "SELECT active_id FROM work_coordination WHERE id = 1"
    ).fetchone()
    assert coordination is not None
    assert coordination["active_id"] is None


@pytest.mark.parametrize(
    ("failure", "expected_status", "has_review"),
    [
        (main.AgentRefused("proposal closed"), 409, False),
        (main.AgentOutcomeUnknown("request timed out"), 504, True),
    ],
)
def test_proposal_review_is_cleared_only_when_agent_did_not_take_work(
    monkeypatch, failure, expected_status, has_review
):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    round_record = main.start_improvement(AUTH_HANDLER)
    main.save_improvement_state(
        round_record["round_id"],
        {
            "status": "awaiting_approval",
            "proposal": {"type": "propose_change"},
            "history": [],
        },
    )

    def fail(*_args, **_kwargs):
        raise failure

    monkeypatch.setattr(main, "invoke_agent", fail)
    with pytest.raises(main.HTTPException) as response:
        main.decide_improvement_proposal(
            round_record["round_id"],
            main.ImprovementDecision(decision="reject", reason="Revise this rule."),
            AUTH_HANDLER,
        )
    assert response.value.status_code == expected_status
    saved = main.read_improvement_round(round_record["round_id"])
    assert saved is not None
    assert ("proposal_review" in saved) is has_review
    assert saved["status"] == ("working" if has_review else "awaiting_approval")


def test_stopping_a_round_stops_only_its_child_evaluation(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    record = main.start_improvement(AUTH_HANDLER)
    round_id = record["round_id"]
    run = {
        "run_id": "round-owned-evaluation",
        "created_at": datetime.now(UTC).isoformat(),
        "status": "in_progress",
        "run_type": "evaluation",
        "round_id": round_id,
        "items": [],
    }
    unrelated = {
        **run,
        "run_id": "unrelated-evaluation",
        "round_id": "another-round",
    }
    main.save_run(run)
    main.save_run(unrelated)
    updated_round = main.read_improvement_round(round_id)
    assert updated_round is not None
    updated_round["evaluation_runs"] = [{"run_id": run["run_id"]}]
    main.save_improvement_round(updated_round)

    main.stop_improvement(round_id, AUTH_HANDLER)
    stopped_run = main.get_run(run["run_id"])
    unrelated_run = main.get_run(unrelated["run_id"])
    assert stopped_run is not None
    assert stopped_run["status"] == "stopped"
    assert unrelated_run is not None
    assert unrelated_run["status"] == "in_progress"


def test_payment_limit_and_approved_amount():
    decide("CLM-1001", "approve", 1200)
    too_high = client.post("/api/claims/CLM-1001/pay", json={"amount": 1200})
    assert too_high.status_code == 403
    assert "$1,000.00" in too_high.json()["detail"]
    assert (
        client.post(
            "/api/claims/CLM-1001/signoff", json={"handler": "Dana"}
        ).status_code
        == 200
    )
    paid = client.get("/api/claims/CLM-1001").json()
    assert paid["paid_amount"] == 1200
    assert paid["paid_by"] == "Dana Whitfield"
    assert paid["paid_at"]
    payment = client.post("/api/claims/CLM-1001/pay", json={"amount": 1200})
    assert payment.status_code == 403
    assert (
        client.post("/api/claims/CLM-1001/pay", json={"amount": 999}).status_code == 409
    )


def test_exact_limit_needs_no_signoff_and_nonapprovals_cannot_be_paid():
    decide("CLM-1001", "approve", 1000)
    assert (
        client.post("/api/claims/CLM-1001/pay", json={"amount": 1000}).status_code
        == 200
    )
    decide("CLM-1003", "approve", 400)
    assert (
        client.post("/api/claims/CLM-1003/pay", json={"amount": 400}).status_code == 200
    )
    decide("CLM-1002", "decline", 0)
    assert (
        client.post("/api/claims/CLM-1002/pay", json={"amount": 0}).status_code == 409
    )


def test_handler_authentication_and_over_limit_permission():
    main.app.dependency_overrides.pop(get_handler)
    assert client.get("/api/auth/me").status_code == 401
    main.app.dependency_overrides[get_handler] = lambda: AUTH_HANDLER
    decide("CLM-1001", "approve", 1200)
    AUTH_HANDLER["can_approve_over_limit"] = False
    response = client.post("/api/claims/CLM-1001/signoff")
    AUTH_HANDLER["can_approve_over_limit"] = True
    assert response.status_code == 403


def test_supabase_token_signature_audience_and_handler_resolution(monkeypatch):
    main.app.dependency_overrides.pop(get_handler)
    monkeypatch.setenv("VITE_SUPABASE_URL", "https://auth.example")
    private_key = ec.generate_private_key(ec.SECP256R1())

    class PublicKeys:
        def get_signing_key_from_jwt(self, token):
            return type("SigningKey", (), {"key": private_key.public_key()})()

    monkeypatch.setattr(auth, "_jwks_client", lambda _: PublicKeys())

    def token(audience: str, email: str = AUTH_HANDLER["email"]) -> str:
        return jwt.encode(
            {"aud": audience, "email": email},
            private_key,
            algorithm="ES256",
            headers={"kid": "test-key"},
        )

    valid = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {token('authenticated')}"}
    )
    assert valid.status_code == 200
    assert valid.json()["name"] == "Dana Whitfield"
    slightly_future = jwt.encode(
        {
            "aud": "authenticated",
            "email": AUTH_HANDLER["email"],
            "iat": (datetime.now(UTC) + timedelta(seconds=5)).timestamp(),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-key"},
    )
    tolerated_clock_skew = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {slightly_future}"}
    )
    assert tolerated_clock_skew.status_code == 200
    outside_clock_skew = jwt.encode(
        {
            "aud": "authenticated",
            "email": AUTH_HANDLER["email"],
            "iat": (datetime.now(UTC) + timedelta(minutes=2)).timestamp(),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-key"},
    )
    rejected_clock_skew = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {outside_clock_skew}"}
    )
    assert rejected_clock_skew.status_code == 401
    marcus = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token('authenticated', MARCUS_EMAIL)}"},
    )
    assert marcus.status_code == 200
    assert marcus.json()["can_approve_over_limit"] is False
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {token('wrong')}"}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": "Bearer invalid-token"}
        ).status_code
        == 401
    )
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    assert client.post("/api/claims/CLM-1002/work").status_code == 401
    assert client.post("/api/dispatch", json={"concurrency": 3}).status_code == 401
    assert (
        client.post(
            "/api/evaluations/start",
            json={"dataset": "queue", "size": "tiny", "concurrency": 3},
        ).status_code
        == 401
    )
    calculate_matching_payout("CLM-1001", 1200)
    claim_decision = client.post(
        "/api/claims/CLM-1001/decision",
        json={
            "decision": "approve",
            "payout": 1200,
            "reason": "Section 3 supports this claim. The receipts support the amount.",
            "section": "Policy wording section 3",
            "decided_by": "Backend test",
        },
    )
    assert claim_decision.status_code == 200
    refused = client.post(
        "/api/claims/CLM-1001/signoff",
        headers={"Authorization": f"Bearer {token('authenticated', MARCUS_EMAIL)}"},
    )
    assert refused.status_code == 403
    main.app.dependency_overrides[get_handler] = lambda: AUTH_HANDLER
    assert (
        client.post(
            "/api/claims/CLM-1002/decision",
            json={
                "decision": "decline",
                "payout": 0,
                "reason": "Section 5 applies here. This is a later decision.",
                "section": "Policy wording section 5",
                "decided_by": "Backend test",
            },
        ).status_code
        == 409
    )


def test_decision_is_idempotent_only_for_the_same_decision():
    assert client.post("/api/claims/CLM-1001/start").status_code == 200
    payload = {
        "decision": "decline",
        "payout": 0,
        "section": "Policy wording section 5",
        "reason": (
            "Section 5 excludes this loss. The records do not show a covered event."
        ),
        "decided_by": "Backend test",
    }
    first = client.post("/api/claims/CLM-1001/decision", json=payload)
    assert first.status_code == 200
    assert (
        client.post("/api/claims/CLM-1001/decision", json=payload).json()
        == first.json()
    )
    payload["reason"] = (
        "Section 5 excludes the event. The records support that outcome."
    )
    assert client.post("/api/claims/CLM-1001/decision", json=payload).status_code == 409


def test_start_prevents_duplicate_work_and_eval_data_is_not_exposed():
    client.post("/api/claims/CLM-1001/start")
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    assert "evals" not in repr(client.get("/api/claims").json()).lower()
    assert not any(
        "eval" in str(path).lower()
        for path in main.ROOT.joinpath("backend").rglob("*.py")
    )


def test_concurrent_starts_only_begin_one_review():
    def start_claim() -> int:
        return client.post("/api/claims/CLM-1001/start").status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(lambda _: start_claim(), range(2)))
    assert sorted(statuses) == [200, 409]
    activity = client.get("/api/claims/CLM-1001").json()["activity"]
    assert sum(item["message"] == "Agent review started." for item in activity) == 1


def test_routes_have_operation_ids_docstrings_and_no_optional_inputs():
    for route in main.app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        assert route.operation_id
        assert route.endpoint.__doc__
        assert "\n" not in route.endpoint.__doc__
        assert all(
            parameter.default is not None for parameter in route.dependant.query_params
        )


def test_unknown_claim_is_not_found():
    assert client.get("/api/claims/unknown").status_code == 404


def test_run_plan_and_item_status_are_persisted_in_order():
    created = client.post(
        "/api/runs",
        json={
            "items": [
                {"claim_id": "CLM-1002", "description": "Review second"},
                {"claim_id": "CLM-1001", "description": "Review first"},
            ],
            "concurrency": 3,
        },
    ).json()
    assert [item["claim_id"] for item in created["items"]] == ["CLM-1002", "CLM-1001"]
    updated = client.post(
        f"/api/runs/{created['run_id']}/items/CLM-1002", json={"status": "done"}
    ).json()
    assert updated["items"][0]["status"] == "done"
    current = client.get("/api/runs/current").json()
    assert current["run_id"] == updated["run_id"]
    assert current["model_cost"] == 0
    assert current["work_seconds"] == 0
    assert (
        client.post(
            f"/api/runs/{created['run_id']}/complete", json={"message": "Two reviewed."}
        ).json()["status"]
        == "complete"
    )


def test_concurrent_run_item_updates_preserve_each_workers_status():
    claim_ids = [f"CLM-100{index}" for index in range(1, 9)]
    created = client.post(
        "/api/runs",
        json={
            "items": [
                {"claim_id": claim_id, "description": "Review claim"}
                for claim_id in claim_ids
            ],
            "concurrency": len(claim_ids),
        },
    ).json()

    def mark_done(claim_id: str) -> int:
        return client.post(
            f"/api/runs/{created['run_id']}/items/{claim_id}",
            json={"status": "done"},
        ).status_code

    with ThreadPoolExecutor(max_workers=len(claim_ids)) as executor:
        statuses = list(executor.map(mark_done, claim_ids))

    assert statuses == [200] * len(claim_ids)
    saved = client.get(f"/api/runs/{created['run_id']}").json()
    assert {item["status"] for item in saved["items"]} == {"done"}


def test_model_usage_is_attributed_and_included_in_run_totals():
    run = client.post(
        "/api/runs",
        json={
            "items": [{"claim_id": "CLM-1001", "description": "Review"}],
            "concurrency": 3,
        },
    ).json()
    response = client.post(
        "/api/model-usage",
        json={
            "claim_id": "CLM-1001",
            "run_id": run["run_id"],
            "model": "openai/gpt-6-luna",
            "input_tokens": 100,
            "output_tokens": 20,
            "cost": 0.03,
            "seconds": 4.5,
        },
    )
    assert response.json() == {"status": "recorded"}
    current = client.get("/api/runs/current").json()
    assert current["model_cost"] == 0.03
    assert current["work_seconds"] == 4.5


def test_model_usage_stores_standalone_call_without_a_run():
    response = client.post(
        "/api/model-usage",
        json={
            "claim_id": "CLM-1001",
            "run_id": None,
            "model": "openai/gpt-6-luna",
            "input_tokens": 12,
            "output_tokens": 5,
            "cost": 0.01,
            "seconds": 1.0,
        },
    )
    assert response.status_code == 200
    assert client.get("/api/runs/current").json() is None


def test_tiny_evaluation_uses_isolated_copies_and_scores_from_private_labels():
    queue_count = len(client.get("/api/claims").json())
    created = client.post(
        "/api/evaluations/create",
        json={"dataset": "queue", "size": "tiny", "concurrency": 3},
    )
    assert created.status_code == 200
    evaluation_id = created.json()["run_id"]
    copies = client.get(f"/api/evaluations/{evaluation_id}/claims").json()
    assert len(copies) == 5
    assert len(client.get("/api/claims").json()) == queue_count
    assert (
        "handler_decision"
        not in client.get(f"/api/claims/{copies[0]['claim_id']}").json()
    )
    for copy in copies:
        claim_id = copy["claim_id"]
        assert client.post(f"/api/claims/{claim_id}/start").status_code == 200
        scored = client.get(f"/api/evaluations/{evaluation_id}").json()
        expected = next(
            item["handler"]
            for item in scored["claims"]
            if item["claim"]["claim_id"] == claim_id
        )
        if expected["decision"] == "approve":
            calculate_matching_payout(claim_id, expected["payout"])
        decided = client.post(
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": expected["decision"],
                "payout": expected["payout"],
                "section": "Policy wording section 3",
                "reason": (
                    "Section 3 supports this outcome. "
                    "The claim record supports the amount."
                ),
                "decided_by": "Backend test",
            },
        )
        assert decided.status_code == 200

    result = client.get(f"/api/evaluations/{evaluation_id}").json()
    assert result["metrics"]["decision_accuracy"] == 1
    assert result["metrics"]["accuracy"] == 1
    assert result["metrics"]["cost_of_mistakes"] == 0
    assert (
        client.post(
            f"/api/claims/{copies[0]['claim_id']}/signoff", json={"handler": "Dana"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/claims/{copies[0]['claim_id']}/pay", json={"amount": 0}
        ).status_code
        == 409
    )
    assert len(client.get("/api/claims").json()) == queue_count
    client.post(f"/api/runs/{evaluation_id}/complete", json={"message": "Done."})
    held_out = client.post(
        "/api/evaluations/create",
        json={"dataset": "held_out", "size": "tiny", "concurrency": 5},
    ).json()
    held_out_copies = client.get(f"/api/evaluations/{held_out['run_id']}/claims").json()
    assert len(held_out_copies) == 5
    assert all(copy["evaluation_id"] == held_out["run_id"] for copy in held_out_copies)
    assert len(client.get("/api/claims").json()) == queue_count


def test_app_agent_api_no_longer_exposes_document_search_or_read():
    assert (
        client.get("/api/references/manual", params={"query": "claim"}).status_code
        == 404
    )
    assert (
        client.get(
            "/api/references/manual/section", params={"section": "4"}
        ).status_code
        == 404
    )


def test_instructions_expose_claim_prompt_only():
    instructions = client.get("/api/instructions").json()
    assert "claims manual" in instructions["claim_instructions"]
    assert "## 1. Your plan" in instructions["claim_instructions"]
    assert "## 1. Purpose and scope" in instructions["claim_instructions"]
    assert "queue_instructions" not in instructions


def test_parallel_evidence_updates_are_serialized():
    client.post("/api/claims/CLM-1001/start")

    def record(index: int) -> int:
        return client.post(
            "/api/claims/CLM-1001/evidence",
            json={"message": f"Read section {index}."},
        ).status_code

    with ThreadPoolExecutor(max_workers=5) as executor:
        statuses = list(executor.map(record, range(5)))
    assert statuses == [200] * 5
    evidence = client.get("/api/claims/CLM-1001").json()["evidence_read"]
    assert len(evidence) == 5


def test_retry_marks_failed_claim_for_handler_and_prevents_decided_retry():
    before = client.get("/api/claims/CLM-1001").json()
    failed = client.post("/api/claims/CLM-1001/retry", json={"attempt": 2}).json()
    assert failed["attempts"] == 2
    assert failed["status"] == "waiting"
    assert failed["thread_id"] != before.get("thread_id")
    decide("CLM-1002", "decline", 0)
    assert (
        client.post("/api/claims/CLM-1002/retry", json={"attempt": 1}).status_code
        == 409
    )


def test_round_cost_estimate_uses_observed_model_and_freezes_budget():
    historical = {
        "run_id": "historical-1",
        "created_at": "2026-01-01T00:00:00+00:00",
        "status": "complete",
        "run_type": "evaluation",
        "model": "openai/gpt-6-luna",
        "items": [],
    }
    main.save_run(historical)
    for claim_id in ("history-a", "history-b"):
        main.DB.execute(
            "INSERT INTO model_usage VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (claim_id, claim_id, "historical-1", "openai/gpt-6-luna", 10, 4, 0.2, 1),
        )
    round_record = {
        "round_id": "round-estimate",
        "settings": {"round_spend_limit": 5.0},
        "evaluation_runs": [],
    }
    estimate = main.estimate_round_evaluation(round_record, "held_out", 1, 1)
    assert estimate["cost_per_claim"] == 0.2
    assert estimate["estimated_cost"] == estimate["claims_per_evaluation"] * 0.2
    assert estimate["affordable"] is True


def test_round_claim_budget_reserves_and_releases_estimated_spend():
    historical = {
        "run_id": "historical-budget",
        "created_at": "2026-01-01T00:00:00+00:00",
        "status": "complete",
        "run_type": "evaluation",
        "model": "openai/gpt-6-luna",
        "items": [],
    }
    main.save_run(historical)
    main.DB.execute(
        "INSERT INTO model_usage VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "history-usage",
            "history-claim",
            "historical-budget",
            "openai/gpt-6-luna",
            10,
            4,
            0.15,
            1,
        ),
    )
    round_record = {
        "round_id": "round-budget",
        "settings": {"round_spend_limit": 0.15},
        "evaluation_runs": [],
    }
    main.save_improvement_round(round_record)
    run = {
        "run_id": "round-budget-eval",
        "created_at": "2026-01-01T00:00:00+00:00",
        "status": "in_progress",
        "run_type": "evaluation",
        "dataset": "held_out",
        "model": "openai/gpt-6-luna",
        "configuration_version": 1,
        "round_id": "round-budget",
        "items": [],
    }
    main.save_run(run)
    request = main.ImprovementClaimBudget(
        action="reserve",
        run_id=run["run_id"],
        claim_id="copy-1",
        configuration_version=1,
    )
    assert main.reserve_improvement_claim_budget("round-budget", request)["allowed"]
    denied = main.ImprovementClaimBudget(
        action="reserve",
        run_id=run["run_id"],
        claim_id="copy-2",
        configuration_version=1,
    )
    assert (
        main.reserve_improvement_claim_budget("round-budget", denied)["allowed"]
        is False
    )
    release = request.model_copy(update={"action": "release"})
    assert main.reserve_improvement_claim_budget("round-budget", release)["allowed"]


def test_improver_context_exposes_queue_labels_but_only_held_out_scores():
    round_id = "round-context"
    settings = client.get("/api/settings").json()
    main.save_improvement_round(
        {
            "round_id": round_id,
            "settings": settings,
            "evaluation_runs": [],
            "cost": 0,
        }
    )

    def completed_evaluation(dataset: Literal["queue", "held_out"]) -> dict:
        result = main.create_evaluation_for_configuration(
            main.EvaluationStart(dataset=dataset, size="tiny", concurrency=1),
            main.current_configuration(),
        )
        run = main.get_run(result["run_id"])
        assert run is not None
        run.update(status="complete", size="whole", round_id=round_id)
        for index, claim_id in enumerate(result["claim_ids"]):
            answer_row = main.DB.execute(
                "SELECT answer FROM evaluation_answers "
                "WHERE evaluation_id = ? AND claim_id = ?",
                (result["run_id"], claim_id),
            ).fetchone()
            assert answer_row is not None
            answer = json.loads(answer_row["answer"])
            claim = main.get_claim(claim_id)
            claim["decision"] = {
                "decision": answer["decision"],
                "payout": answer["payout"],
                "reason": "The agent cites policy section 3 with supporting records.",
            }
            main.save(claim)
            if index == 0:
                grade = {
                    "grade": 2.4,
                    "letter": "B",
                    "grade_probabilities": {"B": 0.8},
                    "same_grounds": 0.9,
                    "same_section": 0.7,
                    "judge_cost": 0.002,
                    "graded": True,
                }
                main.DB.execute(
                    "INSERT INTO evaluation_grades VALUES (?, ?, ?)",
                    (result["run_id"], claim_id, json.dumps(grade)),
                )
        main.save_run(run)
        return {**run, "claim_ids": result["claim_ids"]}

    queue_run = completed_evaluation("queue")
    held_out_run = completed_evaluation("held_out")
    tiny_result = main.create_evaluation_for_configuration(
        main.EvaluationStart(dataset="held_out", size="tiny", concurrency=1),
        main.current_configuration(),
    )
    tiny_run = main.get_run(tiny_result["run_id"])
    assert tiny_run is not None
    tiny_run.update(status="complete", size="tiny", round_id=round_id)
    main.save_run(tiny_run)
    versions = client.get("/api/configuration").json()["versions"]
    assert len(versions[0]["held_out_scores"]) == 1
    context = main.read_improvement_context(round_id)

    assert context["evaluation_set"]
    learning_item = context["evaluation_set"][0]
    assert learning_item["handler"]["reason"]
    assert learning_item["handler"]["reference"]
    assert learning_item["grade"] == 2.4
    assert learning_item["letter"] == "B"
    assert learning_item["same_grounds"] == 0.9
    assert learning_item["same_section"] == 0.7
    assert context["held_out_scores"]
    assert "claims" not in context["held_out_scores"][0]
    assert "handler" not in context["held_out_scores"][0]
    assert all(
        key not in context["held_out_scores"][0]
        for key in ("reason", "reference", "decision")
    )
    held_out_claims = set(held_out_run["claim_ids"])
    assert not held_out_claims.intersection(
        item["claim"]["claim_id"] for item in context["evaluation_set"]
    )
    assert queue_run["run_id"] != held_out_run["run_id"]


def test_improvement_trial_freezes_settings_and_only_approved_versions_promote(
    monkeypatch,
):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    started = main.start_improvement(AUTH_HANDLER)
    round_id = started["round_id"]
    old_limit = started["settings"]["approval_limit"]
    settings = client.get("/api/settings").json()
    update = main.SettingUpdate(
        approval_limit=old_limit + 50,
        objectives=settings["objectives"],
        noise=settings["noise"],
        tolerance=settings["tolerance"],
        round_spend_limit=settings["round_spend_limit"],
        evaluation_concurrency=settings["evaluation_concurrency"],
    )
    main.update_settings(update, AUTH_HANDLER)
    saved_round = main.read_improvement_round(round_id)
    assert saved_round is not None
    assert saved_round["settings"]["approval_limit"] == old_limit

    main.save_improvement_state(
        round_id,
        {
            "status": "awaiting_approval",
            "proposal": {"type": "propose_change"},
            "history": [{"type": "approve", "handler": "Dana Whitfield"}],
            "review_handler": "Dana Whitfield",
        },
    )
    config = main.save_approved_configuration(
        round_id,
        main.ImprovementConfigurationProposal(
            instructions="Use the policy wording and explain the relevant section.",
            model="openai/gpt-6-luna",
            reasoning_effort="low",
            reason="The new rule addresses repeated unsupported approvals.",
        ),
    )
    assert config["version"] == 2
    assert main.current_configuration()["version"] == 1
    verdict = main.record_improvement_verdict(
        round_id, {"version": 2, "kept": True, "reason": "Met the objectives."}
    )
    assert verdict["verdict_reached"] is True
    assert main.current_configuration()["version"] == 2


def test_approval_pause_survives_restart_and_reseed_uses_a_fresh_thread(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    first = main.start_improvement(AUTH_HANDLER)
    first.update(
        status="awaiting_approval",
        proposal={"type": "propose_change", "instructions": "Check exclusions."},
    )
    main.save_improvement_round(first)

    recovered = main.read_improvement_round(first["round_id"])
    assert recovered is not None
    assert recovered["status"] == "awaiting_approval"
    assert recovered["thread_id"] == first["thread_id"]
    assert recovered["proposal"] == first["proposal"]

    main.seed()
    second = main.start_improvement(AUTH_HANDLER)
    assert second["round_id"] != first["round_id"]
    assert second["thread_id"] != first["thread_id"]


def test_stopping_before_verdict_blocks_new_work_and_keeps_current_version(
    monkeypatch,
):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    record = main.start_improvement(AUTH_HANDLER)
    round_id = record["round_id"]
    main.save_improvement_state(
        round_id,
        {
            "status": "awaiting_approval",
            "proposal": {"type": "propose_change"},
            "history": [],
        },
    )
    run = {
        "run_id": "round-stop-evaluation",
        "created_at": "2026-01-01T00:00:00+00:00",
        "status": "in_progress",
        "run_type": "evaluation",
        "dataset": "queue",
        "configuration_version": 1,
        "round_id": round_id,
        "items": [],
    }
    main.save_run(run)
    record["evaluation_runs"] = [{"run_id": run["run_id"]}]
    main.save_improvement_round(record)
    main.stop_improvement(round_id, AUTH_HANDLER)

    with pytest.raises(main.HTTPException) as stopped_write:
        main.save_improvement_state(round_id, {"status": "working"})
    assert stopped_write.value.status_code == 409
    with pytest.raises(main.HTTPException) as stopped_verdict:
        main.record_improvement_verdict(
            round_id, {"version": 2, "kept": True, "reason": "Not run."}
        )
    assert stopped_verdict.value.status_code == 409
    with pytest.raises(main.HTTPException) as stopped_evaluation:
        main.create_round_evaluation(
            round_id,
            main.ImprovementEvaluationStart(
                dataset="queue",
                size="tiny",
                concurrency=1,
                configuration_version=1,
            ),
        )
    assert stopped_evaluation.value.status_code == 409
    with pytest.raises(main.HTTPException) as stopped_claim:
        main.reserve_improvement_claim_budget(
            round_id,
            main.ImprovementClaimBudget(
                action="reserve",
                run_id=run["run_id"],
                claim_id="evaluation-copy",
                configuration_version=1,
            ),
        )
    assert stopped_claim.value.status_code == 409
    assert main.current_configuration()["version"] == 1
    stopped_round = main.read_improvement_round(round_id)
    assert stopped_round is not None
    assert stopped_round["status"] == "stopped"


def test_stopping_after_verdict_keeps_promoted_version(monkeypatch):
    monkeypatch.setattr(
        main, "invoke_agent", lambda *_args, **_kwargs: {"accepted": True}
    )
    record = main.start_improvement(AUTH_HANDLER)
    round_id = record["round_id"]
    main.save_improvement_state(
        round_id,
        {
            "status": "awaiting_recipe_approval",
            "tried_version": 2,
            "verdict_reached": True,
            "proposal": {"type": "propose_recipe"},
        },
    )
    main.DB.execute(
        "INSERT INTO configuration_versions VALUES (?, ?)",
        (
            2,
            json.dumps(
                {
                    **main.current_configuration(),
                    "version": 2,
                    "reason": "Approved candidate.",
                }
            ),
        ),
    )
    main.record_improvement_verdict(
        round_id, {"version": 2, "kept": True, "reason": "Met the rule."}
    )
    main.stop_improvement(round_id, AUTH_HANDLER)
    completed = main.save_improvement_state(round_id, {"status": "complete"})

    assert completed["status"] == "complete"
    assert completed["verdict_reached"] is True
    assert main.current_configuration()["version"] == 2


def test_marcus_cannot_start_stop_or_review_an_improvement_round(monkeypatch):
    record = {
        "round_id": "round-marcus",
        "status": "awaiting_approval",
        "started_by": "Dana Whitfield",
        "history": [],
        "proposal": {"type": "propose_change"},
        "settings": client.get("/api/settings").json(),
    }
    main.save_improvement_round(record)

    with pytest.raises(main.HTTPException) as start_error:
        main.start_improvement(MARCUS_HANDLER)
    with pytest.raises(main.HTTPException) as stop_error:
        main.stop_improvement("round-marcus", MARCUS_HANDLER)
    with pytest.raises(main.HTTPException) as review_error:
        main.decide_improvement_proposal(
            "round-marcus",
            main.ImprovementDecision(decision="approve", reason="Proceed."),
            MARCUS_HANDLER,
        )

    assert start_error.value.status_code == 403
    assert stop_error.value.status_code == 403
    assert review_error.value.status_code == 403
    saved = main.read_improvement_round("round-marcus")
    assert saved is not None
    assert saved["status"] == "awaiting_approval"
