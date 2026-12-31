"""Tests for the context layer's real files and Lambda entry point."""

import json
from importlib import reload
from pathlib import Path

import pytest

from backend import context_data, main
from context import server


def test_prepared_documents_have_numbered_sections_without_front_matter():
    for name, document in server.DATA["documents"].items():
        sections = document["sections"]
        assert sections
        assert [item.number for item in sections] == list(range(1, len(sections) + 1))
        assert all(item.title and item.content.startswith("## ") for item in sections)
        assert all("source:" not in item.content for item in sections)
        assert document["version"] in document["content"]
        assert name + ".md" == sections[0].source["file"]


def test_documents_are_split_once_when_the_service_module_starts(monkeypatch):
    calls = []
    original = Path.read_text

    def counted(path: Path, *args, **kwargs):
        if path.name in {"policy_wording.md", "claims_manual.md"}:
            calls.append(path.name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counted)
    reload(server)
    assert calls == ["policy_wording.md", "claims_manual.md"]
    server.search_documents("delay")
    server.read_section("policy_wording", 3)
    assert calls == ["policy_wording.md", "claims_manual.md"]


def test_context_tools_cover_all_files_and_provenance():
    assert set(server.DATA) == {
        "data_dictionary",
        "glossary",
        "plans",
        "claim_rules",
        "reference_data",
        "documents",
    }
    assert len(server.DATA["documents"]) == 2

    term = server.lookup_term("dEdUcTiBlE")
    assert term["found"] is True
    assert term["term"] == "Deductible"
    assert term["sources"][0] == {
        "file": "glossary.yaml",
        "system": "The policy wording, version 2026.1",
        "owner": "Legal",
        "reviewed": "2026-09-01",
    }
    unknown = server.lookup_term("unknown term")
    assert unknown["found"] is False
    assert "Deductible" in unknown["known_terms"]

    fields = server.describe_fields("claim")
    assert fields["fields"]
    assert fields["sources"][0]["file"] == "data_dictionary.yaml"
    plan = server.get_plan("premium")
    assert plan["trip_delay_waiting_hours"] == 6
    assert "baggage" in plan["deductible_applies_to"]
    assert plan["add_ons"]
    rules = server.get_claim_rules()
    assert {item["rule"] for item in rules["rules"]} >= {
        "filing_window",
        "repeat_claims",
    }
    assert rules["sources"][0]["owner"] == "Head of claims operations"

    references = server.search_reference_data("HURRICANE BAHAMAS")
    assert len(references["facts"]) == 1
    assert references["facts"][0]["topic"] == "events"
    assert references["sources"][0]["file"] == "reference_data.yaml"
    assert server.search_reference_data("bahama")["facts"] == []

    documents = server.search_documents("trip delay")
    assert documents["sections"]
    assert {item["document"] for item in documents["sections"]} == {
        "policy_wording",
        "claims_manual",
    }
    assert all(item["source"]["file"].endswith(".md") for item in documents["sections"])
    assert len(server.search_documents("no matching passage")["sources"]) == 2
    section = server.read_section("policy_wording", 3)
    assert section["title"] == "Trip Delay"
    assert "source:" not in section["content"]
    assert section["sources"][0]["file"] == "policy_wording.md"
    with pytest.raises(ValueError, match="Section 99 was not found"):
        server.read_section("claims_manual", 99)


def test_read_only_mcp_api_lists_exactly_seven_tools():
    expected = {
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    }
    client = server.build_server()
    assert set(client._tool_manager._tools) == expected
    assert all(
        tool.description and "\n" not in tool.description
        for tool in client._tool_manager._tools.values()
    )


def function_url_event(request: dict) -> dict:
    """Build a Function URL event with a non-local hostname."""
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": "/mcp",
        "rawQueryString": "",
        "headers": {
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
            "host": "context-id.lambda-url.us-east-1.on.aws",
            "mcp-protocol-version": "2025-03-26",
            "x-forwarded-proto": "https",
            "x-forwarded-port": "443",
        },
        "requestContext": {
            "http": {
                "method": "POST",
                "path": "/mcp",
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "context-test",
            }
        },
        "body": json.dumps(request),
        "isBase64Encoded": False,
    }


def test_lambda_handler_accepts_function_url_host_twice_in_one_process():
    listed = server.handler(
        function_url_event(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        ),
        None,
    )
    assert listed["statusCode"] == 200
    listed_body = json.loads(listed["body"])
    assert {tool["name"] for tool in listed_body["result"]["tools"]} == {
        "lookup_term",
        "describe_fields",
        "get_plan",
        "get_claim_rules",
        "search_reference_data",
        "search_documents",
        "read_section",
    }

    called = server.handler(
        function_url_event(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "get_plan", "arguments": {"plan": "economy"}},
            }
        ),
        None,
    )
    assert called["statusCode"] == 200
    assert "UnderCover Economy" in called["body"]


def test_backend_seed_inputs_come_from_context_and_legacy_files_are_unread(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    old_files = {
        path: path.read_bytes()
        for path in (
            root / "data" / "plans.json",
            root / "data" / "policy_wording.md",
            root / "data" / "claims_manual.md",
        )
    }
    plans = context_data.load_plans()
    documents = context_data.load_documents()
    assert plans == [item for item in server.DATA["plans"]["plans"]]
    assert documents["policy_wording"]["version"] == "2026.1"
    assert documents["claims_manual"]["version"] == "2026.2"
    original_read_text = Path.read_text

    def reject_legacy_files(path: Path, *args, **kwargs):
        if path.resolve() in old_files:
            raise AssertionError(f"Tried to read legacy context file: {path}")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", reject_legacy_files)
    main.seed()
    assert not hasattr(main, "WORDING")
    assert not hasattr(main, "MANUAL")
    seeded = {
        row["name"]: row
        for row in main.DB.execute("SELECT name, version, content FROM documents")
    }
    assert seeded["policy_wording"]["version"] == documents["policy_wording"]["version"]
    assert seeded["policy_wording"]["content"] == documents["policy_wording"]["content"]
    assert seeded["claims_manual"]["version"] == documents["claims_manual"]["version"]
    assert seeded["claims_manual"]["content"] == documents["claims_manual"]["content"]
    assert main.PLANS["premium"] == next(
        plan for plan in plans if plan["plan"] == "premium"
    )
    assert all(path.read_bytes() == content for path, content in old_files.items())
    instructions = main.current_configuration()["instructions"]
    assert instructions.endswith(
        documents["policy_wording"]["content"]
        + "\n\n"
        + documents["claims_manual"]["content"]
    )
