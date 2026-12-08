import builtins
import pathlib

from backend import seed
from backend.db import connect


def test_queue_is_seeded_in_order(client):
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert claims[0]["claim_id"] == "CLM-1001"
    assert claims[0]["customer_name"] == "Maya Patel"
    assert {claim["status"] for claim in claims} == {"waiting"}
    assert [c["claim_id"] for c in claims] == sorted(c["claim_id"] for c in claims)


def test_get_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert sum(item["amount"] for item in claim["items"]) == 420.0
    assert len(claim["documents"]) == 4
    assert claim["decision"] is None


def test_unknown_claim(client):
    response = client.get("/api/claims/CLM-9999")
    assert response.status_code == 404


def test_get_policy_with_plan(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["trip_delay_max"] == 800.0
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_unknown_policy(client):
    assert client.get("/api/policies/POL-0000").status_code == 404


def test_get_customer(client):
    customer = client.get("/api/customers/CUS-3001").json()
    assert [c["claim_id"] for c in customer["previous_claims"]] == ["CLM-0412"]


def test_policy_wording(client):
    text = client.get("/api/policy-wording").json()["text"]
    assert "## 10. How we work out your payment" in text


def test_instructions(client):
    instructions = client.get("/api/instructions").json()
    assert instructions["queue"].startswith("# UnderCover queue instructions")
    assert instructions["claim"].startswith("# UnderCover Agent instructions")


def test_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["handler_id"] for h in handlers] == ["HND-01", "HND-02", "HND-03"]


def test_seed_reads_only_named_files(monkeypatch):
    opened: list[str] = []
    original_read_text = pathlib.Path.read_text
    original_open = builtins.open

    def tracking_read_text(path, *args, **kwargs):
        opened.append(str(path))
        return original_read_text(path, *args, **kwargs)

    def tracking_open(file, *args, **kwargs):
        opened.append(str(file))
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", tracking_read_text)
    monkeypatch.setattr(builtins, "open", tracking_open)
    seed.seed(connect())
    assert opened
    assert not any("evals" in path or "security" in path for path in opened)
    assert any("claims_manual" in path for path in opened)


def test_reseed_replaces_everything(client):
    connection = connect()
    connection.execute("UPDATE claims SET status = 'decided'")
    seed.seed(connection)
    assert {c["status"] for c in client.get("/api/claims").json()} == {"waiting"}


def test_every_operation_is_documented(client):
    schema = client.get("/openapi.json").json()
    for path in schema["paths"].values():
        for operation in path.values():
            assert operation["operationId"]
            assert operation["description"]
            for parameter in operation.get("parameters", []):
                assert parameter["required"]
