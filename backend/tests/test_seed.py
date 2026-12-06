from fastapi.testclient import TestClient

from backend import db
from backend.main import app
from backend.seed import main, seed


def test_seed_counts_the_records(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    assert seed() == {"claims": 25, "policies": 50, "customers": 49, "handlers": 3}


def test_seed_resets_the_queue(client):
    with db.connect() as connection:
        connection.execute("UPDATE claims SET status = 'decided'")
    seed()
    assert {c["status"] for c in client.get("/api/claims").json()} == {"waiting"}


def test_seed_from_the_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    main()
    assert "25 claims, 50 policies, 49 customers, 3 handlers" in capsys.readouterr().out


def test_backend_seeds_a_missing_database_on_startup(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    assert not db.path().exists()
    with TestClient(app) as client:
        assert len(client.get("/api/claims").json()) == 25


def test_api_operations_follow_the_tech_stack_rules(client):
    schema = client.get("/openapi.json").json()
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            where = f"{method.upper()} {path}"
            assert operation.get("operationId"), where
            assert operation.get("description"), where
            assert "\n" not in operation["description"], where
            assert all(p["required"] for p in operation.get("parameters", [])), where
            body = operation.get("requestBody", {}).get("content", {})
            for content in body.values():
                name = content["schema"]["$ref"].split("/")[-1]
                model = schema["components"]["schemas"][name]
                assert set(model.get("required", [])) == set(model["properties"]), where
