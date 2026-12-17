from pathlib import Path

from backend import seed as seed_command
from backend.db import DATA, seed
from backend.main import app


def test_seed_command(capsys):
    seed_command.main()
    output = capsys.readouterr().out
    assert "25 claims, 50 policies, 49 customers, 3 plans, 3 handlers" in output


def test_seed_never_reads_the_answer_key(monkeypatch):
    read: list[Path] = []
    read_text = Path.read_text

    def spy(self, *args, **kwargs):
        read.append(self.resolve())
        return read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy)
    seed()
    assert DATA / "claims.json" in read
    for path in read:
        assert DATA / "evals" not in path.parents
        assert DATA / "security" not in path.parents


def test_queue(client):
    queue = client.get("/api/claims").json()
    assert [c["claim_id"] for c in queue] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["status"] for c in queue} == {"waiting"}
    assert queue[0]["claimant"] == "Maya Patel"
    assert queue[0]["decision"] is None
    assert "CLM-1901" not in {c["claim_id"] for c in queue}


def test_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["amount_claimed"] == 420.0
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["story"].startswith("My flight home from Rome")
    assert claim["decision"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_unknown_claim(client):
    response = client.get("/api/claims/CLM-9999")
    assert response.status_code == 404
    assert response.json() == {"detail": "CLM-9999 not found"}


def test_policy(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["trip_delay_max"] == 800.0
    assert policy["plan_details"]["deductible"] == 50.0
    assert policy["add_on_details"] == []


def test_policy_with_add_ons(client):
    policies = [
        client.get(f"/api/policies/{c['policy_id']}").json()
        for c in (
            client.get(f"/api/claims/{q['claim_id']}").json()
            for q in client.get("/api/claims").json()
        )
    ]
    with_add_ons = [p for p in policies if p["add_ons"]]
    assert with_add_ons
    for policy in with_add_ons:
        assert [a["add_on"] for a in policy["add_on_details"]] == policy["add_ons"]


def test_claim_history(client):
    history = client.get("/api/customers/CUS-3001/history").json()
    assert history["name"] == "Maya Patel"
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    for private in ("email", "phone", "date_of_birth", "address"):
        assert private not in history


def test_policy_wording(client):
    wording = client.get("/api/policy-wording").json()["content"]
    assert wording.startswith("# UnderCover Travel Insurance: Policy Wording")


def test_instructions(client):
    instructions = client.get("/api/instructions").json()["content"]
    assert instructions.startswith("# The UnderCover Agent")


def test_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]


def test_every_operation_is_documented_with_no_optional_inputs():
    schema = app.openapi()
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            name = f"{method.upper()} {path}"
            assert operation.get("operationId"), name
            assert operation.get("description"), name
            assert "\n" not in operation["description"].strip(), name
            for parameter in operation.get("parameters", []):
                assert parameter["required"], name
            if "requestBody" in operation:
                ref = operation["requestBody"]["content"]["application/json"]["schema"][
                    "$ref"
                ]
                body = schema["components"]["schemas"][ref.split("/")[-1]]
                assert set(body["properties"]) == set(body["required"]), name
