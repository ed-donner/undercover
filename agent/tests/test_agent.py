import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from pydantic import Field

from agent import __main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """Give scripted replies in place of a real model."""

    observed: list[list[BaseMessage]] = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        assert [tool.name for tool in tools] == ["record_decision"]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.observed.append(messages)
        return super()._generate(messages, stop, run_manager, **kwargs)


def stub(payout=42000, outcome="approve", section=3):
    decision = {
        "outcome": outcome,
        "payout_cents": payout,
        "reason_sentences": [
            "The policy terms determine the claim outcome.",
            "The submitted evidence supports this decision.",
        ],
        "policy_section": section,
    }
    call = {"name": "record_decision", "args": decision, "id": "decision"}
    return StubModel(
        messages=iter(
            [AIMessage(content="", tool_calls=[call]), AIMessage(content="Done.")]
        )
    )


def relay(client, request):
    response = client.request(
        request.method,
        str(request.url),
        headers=dict(request.headers),
        content=request.content,
    )
    return httpx.Response(response.status_code, content=response.content)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "pilot.sqlite3"))
    with TestClient(app) as client:

        def transport(request):
            assert request.url.path.startswith("/api/")
            return relay(client, request)

        monkeypatch.setattr(
            main,
            "backend",
            lambda: httpx.Client(
                base_url="http://testserver", transport=httpx.MockTransport(transport)
            ),
        )
        yield client


def test_run_fetches_context_and_pays(client):
    llm = stub()
    result = main.run("CLM-1001", "thread-1", llm)
    assert result["status"] == "decided"
    assert result["decision"]["payout_cents"] == 42000
    assert result["decision"]["policy_section"] == 3
    assert result["payment"]["amount_cents"] == 42000
    system, user = llm.observed[0]
    assert system.content == client.get("/api/agent-instructions").json()["text"]
    prompt = user.text
    assert all(
        term in prompt
        for term in (
            '"previous_claims"',
            '"documents"',
            '"add_ons"',
            '"plan": "premium"',
            "Meridian Air",
            "## 12. Definitions",
        )
    )
    assert (
        client.post("/api/agent-instructions", json={"text": "Changed"}).status_code
        == 405
    )
    detail = client.get("/api/claims/CLM-1001").json()
    assert [event["event_type"] for event in detail["activity"]] == [
        "started",
        "claim_read",
        "policy_wording_read",
        "decided",
        "paid",
    ]


@pytest.mark.parametrize(
    ("payout", "outcome", "section", "status"),
    [
        (0, "decline", 9, "decided"),
        (0, "refer", 11, "decided"),
        (25000, "approve", 5, "decided"),
        (100001, "approve", 7, "waiting_for_sign_off"),
    ],
)
def test_dispositions(client, payout, outcome, section, status):
    result = main.run("CLM-1001", "thread-1", stub(payout, outcome, section))
    assert result["status"] == status
    assert result["decision"]["outcome"] == outcome
    assert result["decision"]["payout_cents"] == payout
    if outcome == "approve" and status == "decided":
        assert result["payment"]["amount_cents"] == payout
    else:
        assert result["payment"] is None


def test_bad_or_missing_decision_releases_claim(client):
    bad = stub(section=42)
    with pytest.raises(main.RunError, match="without recording a decision"):
        main.run("CLM-1001", "bad-section", bad)
    assert "Decision rejected" in bad.observed[-1][-1].text
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_model_failure_releases_claim(client):
    def fail():
        raise RuntimeError("model unavailable")
        yield

    with pytest.raises(main.RunError, match="model unavailable"):
        main.run("CLM-1001", "failed", StubModel(messages=fail()))
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


@pytest.mark.parametrize("lost_response", [True, False])
def test_payment_failure_preserves_decision(client, monkeypatch, lost_response):
    def transport(request):
        if request.url.path.endswith("/payment"):
            if lost_response:
                assert relay(client, request).status_code == 200
                raise httpx.ReadTimeout("Response lost", request=request)
            return httpx.Response(503)
        return relay(client, request)

    monkeypatch.setattr(
        main,
        "backend",
        lambda: httpx.Client(
            base_url="http://testserver", transport=httpx.MockTransport(transport)
        ),
    )
    if lost_response:
        assert (
            main.run("CLM-1001", "thread-1", stub())["payment"]["amount_cents"] == 42000
        )
    else:
        with pytest.raises(httpx.HTTPStatusError):
            main.run("CLM-1001", "thread-1", stub())
    saved = client.get("/api/claims/CLM-1001").json()
    assert saved["decision"]["payout_cents"] == 42000
    assert bool(saved["payment"]) is lost_response


def test_cli_only_selected_claim_and_unknown(client, monkeypatch, capsys):
    monkeypatch.setattr(main, "model", stub)
    assert cli.main(["CLM-1001"]) == 0
    assert "CLM-1001: approve, $420.00 (decided)" in capsys.readouterr().out
    assert client.get("/api/claims/CLM-1002").json()["status"] == "waiting"
    assert cli.main(["unknown"]) == 1
    assert "unknown" in capsys.readouterr().err


def test_cli_waiting_order_continues_and_reports_empty(client, monkeypatch, capsys):
    monkeypatch.setattr(main, "model", stub)
    for number in range(1004, 1026):
        client.post(f"/api/claims/CLM-{number}/start", json={"thread_id": "other"})
    seen = []

    def run(claim_id, thread_id):
        seen.append(claim_id)
        if claim_id == "CLM-1002":
            raise main.RunError("test failure")
        return main.run(claim_id, thread_id)

    monkeypatch.setattr(cli, "run", run)
    assert cli.main([]) == 1
    assert seen == ["CLM-1001", "CLM-1002", "CLM-1003"]
    assert "CLM-1002: test failure" in capsys.readouterr().err
    monkeypatch.setattr(cli, "run", main.run)
    assert cli.main([]) == 0
    capsys.readouterr()
    assert cli.main([]) == 0
    assert capsys.readouterr().out == "No waiting claims.\n"


def test_model_settings(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    configured = main.model()
    assert configured.model_name == "openai/gpt-6-luna"
    assert configured.openai_api_base == "https://openrouter.ai/api/v1"
    assert configured.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(main.RunError, match="OPENROUTER_API_KEY"):
        main.model()
