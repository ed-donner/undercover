"""Tests for the improver-only backend client."""

from agent import improver_api


def test_improver_client_routes_every_round_operation(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"settings": {"evaluation_concurrency": 5}}

    class Client:
        def __init__(self, *, base_url, timeout, auth):
            calls.append(("client", base_url, timeout, auth))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def request(self, method, path, json=None):
            calls.append((method, path, json))
            return Response()

    monkeypatch.setattr(improver_api.httpx, "Client", Client)
    backend = improver_api.ImproverBackend("round-7")
    backend.get_round()
    backend.current_recipe()
    backend.estimate_evaluations("held_out", 2, 2)
    backend.read_results()
    backend.save_state({"stage": "proposal"})
    backend.propose_configuration({"model": "approved"})
    backend.propose_recipe({"recipe": "approved"})
    backend.start_evaluation("queue", 2)
    backend.get_evaluation("run-4")
    backend.save_verdict({"kept": True})
    backend.record_model_usage({"cost": 0.01})

    assert len(calls) == 24
    assert calls[0][:3] == ("client", "http://localhost:8000", 180)
    assert calls[1] == ("GET", "/api/service/improvements/round-7", None)
    assert calls[5] == (
        "POST",
        "/api/improvements/round-7/estimate",
        {"dataset": "held_out", "configuration_version": 2, "count": 2},
    )
    assert calls[-1] == (
        "POST",
        "/api/model-usage",
        {"cost": 0.01},
    )
