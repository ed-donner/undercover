import pytest

from backend.seed import DATA


def test_list_claims_in_queue_order(client):
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert [c["claim_id"] for c in claims] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0]["customer_name"] == "Maya Patel"
    assert claims[0]["decision"] is None


def test_get_claim_in_full(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420.0
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["payout"] is None
    assert claim["paid_amount"] is None


def test_get_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["trip"]["departs_on"] == "2026-06-10"
    assert policy["trip"]["returns_on"] == "2026-06-18"
    assert policy["trip"]["trip_cost"] == 3100.0


def test_claim_history_has_no_contact_details(client):
    history = client.get("/api/customers/CUS-3001/claim-history").json()
    assert set(history) == {"customer_id", "name", "customer_since", "previous_claims"}
    assert history["name"] == "Maya Patel"
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]


def test_policy_wording(client):
    wording = client.get("/api/policy-wording").json()["wording"]
    assert wording == (DATA / "policy_wording.md").read_text(encoding="utf-8")


def test_list_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]
    assert "email" not in handlers[0]


@pytest.mark.parametrize(
    ("path", "detail"),
    [
        ("/api/claims/CLM-9999", "No claim CLM-9999"),
        ("/api/policies/POL-9999", "No policy POL-9999"),
        ("/api/customers/CUS-9999/claim-history", "No customer CUS-9999"),
    ],
)
def test_unknown_records_are_not_found(client, path, detail):
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["detail"] == detail


def test_instructions(client):
    instructions = client.get("/api/instructions").json()["instructions"]
    assert instructions.startswith("You are the UnderCover Agent.")
