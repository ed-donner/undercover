import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.main import app
from backend.seed import read, seed


def test_seed_says_what_it_loaded(client):
    assert seed().startswith(
        "Seeded 25 claims, 50 policies, 49 customers and 3 handlers into "
    )


def test_seed_holds_only_the_queue(client):
    claim_ids = [claim["claim_id"] for claim in client.get("/api/claims").json()]
    assert claim_ids == [claim["claim_id"] for claim in read("claims.json")]
    assert len(claim_ids) == 25


def test_backend_seeds_a_missing_database(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "new.db"))
    with TestClient(app) as client:
        assert len(client.get("/api/claims").json()) == 25
    assert db.path().exists()


def test_queue_is_in_order_and_waiting(client):
    claims = client.get("/api/claims").json()
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "customer_id": "CUS-3001",
        "customer_name": "Maya Patel",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "status": "waiting",
        "decision": None,
        "payout": None,
    }
    assert claims[-1]["claim_id"] == "CLM-1025"
    assert {claim["status"] for claim in claims} == {"waiting"}


def test_get_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["policy_id"] == "POL-2001"
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["decision"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_get_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["travelers"] == ["Maya Patel"]
    assert policy["trip"]["returns_on"] == "2026-06-18"


def test_claim_history_leaves_out_contact_details(client):
    history = client.get("/api/customers/CUS-3001/history").json()
    assert set(history) == {"customer_id", "name", "previous_claims"}
    assert history["name"] == "Maya Patel"
    assert [claim["claim_id"] for claim in history["previous_claims"]] == ["CLM-0412"]


def test_policy_wording(client):
    wording = client.get("/api/policy-wording").json()
    assert wording["version"] == "2026.1"
    assert wording["text"].startswith("# UnderCover Travel Insurance: Policy Wording")


def test_list_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [handler["name"] for handler in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]


@pytest.mark.parametrize(
    "path",
    [
        "/api/claims/CLM-9999",
        "/api/policies/POL-9999",
        "/api/customers/CUS-9999/history",
    ],
)
def test_unknown_ids_are_not_found(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["detail"].endswith("9999 not found")
