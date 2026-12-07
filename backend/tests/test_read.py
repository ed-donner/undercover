import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.main import app

client = TestClient(app)


def test_list_claims():
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert {c["state"] for c in claims} == {"waiting"}
    assert claims[0]["claim_id"] == "CLM-1001"
    assert claims[0]["customer_name"] == "Maya Patel"
    assert claims[0]["decision"] is None


def test_seeding_is_repeatable():
    client.get("/api/claims")
    client.get("/api/claims")
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 25


def test_get_claim():
    claim = client.get("/api/claims/CLM-1001").json()
    assert len(claim["items"]) == 3
    assert claim["documents"]
    assert claim["state"] == "waiting"
    assert "status" not in claim


@pytest.mark.parametrize(
    "path",
    ["claims/CLM-0", "policies/POL-0", "customers/CUS-0", "plans/gold"],
)
def test_missing_record(path):
    assert client.get(f"/api/{path}").status_code == 404


def test_records():
    claim = client.get("/api/claims/CLM-1001").json()
    policy = client.get(f"/api/policies/{claim['policy_id']}").json()
    assert policy["plan"] == "premium"
    customer = client.get(f"/api/customers/{claim['customer_id']}").json()
    assert customer["previous_claims"]
    assert client.get("/api/plans/premium").json()["deductible"] == 50
    assert len(client.get("/api/handlers").json()) == 3
    assert client.get("/api/settings").json()["payout_approval_limit"] == 1000


def test_documents():
    assert "Policy Wording" in client.get("/api/policy-wording").json()["text"]
    assert "UnderCover Agent" in client.get("/api/instructions").json()["text"]


def test_operations_are_described_and_required():
    spec = client.get("/openapi.json").json()
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            assert op["operationId"], path
            assert op["summary"] or op["description"], path
            for param in op.get("parameters", []):
                assert param["required"], (path, method)
