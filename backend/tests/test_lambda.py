"""Tests for the Lambda entry point, static serving and database settings."""

import json
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.pool import NullPool

from backend import database, main
from backend.lambda_handler import handler

LAMBDA_CONTEXT: Any = None


def function_url_event(path: str) -> dict:
    """Create a minimal API Gateway Function URL v2 event."""
    return {
        "version": "2.0",
        "routeKey": f"GET {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "undercover.lambda-url.example"},
        "requestContext": {
            "http": {
                "method": "GET",
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "lambda-test",
            }
        },
        "isBase64Encoded": False,
    }


def test_lambda_handler_serves_health_dashboard_and_json_api_404(monkeypatch, tmp_path):
    assert handler is main.handler
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover-test")

    def no_seed(*_args, **_kwargs):
        raise AssertionError("Lambda requests must not seed the database")

    monkeypatch.setattr(main, "seed", no_seed)
    build = tmp_path / "dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text(
        "<main>UnderCover dashboard</main>", encoding="utf-8"
    )
    (build / "assets" / "app.js").write_text("window.ready = true;", encoding="utf-8")
    monkeypatch.setattr(main, "DASHBOARD_DIST", build)

    health = handler(function_url_event("/api/health"), LAMBDA_CONTEXT)
    assert health["statusCode"] == 200
    assert json.loads(health["body"]) == {"status": "ok"}

    root = handler(function_url_event("/"), LAMBDA_CONTEXT)
    assert root["statusCode"] == 200
    assert "UnderCover dashboard" in root["body"]

    deep_link = handler(function_url_event("/claims/CLM-1001"), LAMBDA_CONTEXT)
    assert deep_link["statusCode"] == 200
    assert deep_link["body"] == root["body"]

    asset = handler(function_url_event("/assets/app.js"), LAMBDA_CONTEXT)
    assert asset["statusCode"] == 200
    assert asset["body"] == "window.ready = true;"

    missing_api = handler(function_url_event("/api/missing"), LAMBDA_CONTEXT)
    assert missing_api["statusCode"] == 404
    assert json.loads(missing_api["body"]) == {"detail": "Not Found"}


def test_app_lifespan_seeds_only_for_local_server(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "seed", lambda reset=False: calls.append(reset))
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    with TestClient(main.app):
        pass
    assert calls == [False]

    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover-test")
    with TestClient(main.app):
        pass
    assert calls == [False]


def test_dashboard_fallback_preserves_404_when_no_build_exists(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DASHBOARD_DIST", tmp_path / "missing")
    response = TestClient(main.app).get("/claims/CLM-1001")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_lambda_database_uses_null_pool_and_opens_a_connection_per_operation(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover-test")
    db = database.create_database(f"sqlite:///{tmp_path / 'lambda.sqlite'}")
    assert isinstance(db.engine.pool, NullPool)
    connections = []
    event.listen(db.engine, "connect", lambda *_: connections.append(True))
    first = db.execute("SELECT 1 AS ready").fetchone()
    second = db.execute("SELECT 2 AS ready").fetchone()
    assert first is not None
    assert first["ready"] == 1
    assert second is not None
    assert second["ready"] == 2
    assert len(connections) == 2


def test_lambda_postgres_disables_prepared_statements(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover-test")
    real_create_engine = database.create_engine
    calls = []

    def capture_create_engine(url, **kwargs):
        calls.append(kwargs)
        return real_create_engine(url, **kwargs)

    monkeypatch.setattr(database, "create_engine", capture_create_engine)
    db = database.create_database(
        "postgresql+psycopg://user:password@example.invalid/db",
        initialize_schema=False,
    )
    assert isinstance(db.engine.pool, NullPool)
    assert calls[0]["connect_args"]["prepare_threshold"] is None
    assert "pool_size" not in calls[0]
    db.engine.dispose()
