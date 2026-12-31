"""Read-only MCP tools over the business-owned files in this package."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from mangum import Mangum
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

ROOT = Path(__file__).resolve().parent
DocumentName = Literal["policy_wording", "claims_manual"]
RecordName = Literal["claim", "policy", "previous_claim"]
PlanName = Literal["economy", "premium", "first"]
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Section:
    """A numbered document section prepared at process start."""

    document: str
    number: int
    title: str
    content: str
    source: dict[str, str]


def read_yaml(name: str) -> dict[str, Any]:
    """Read a context YAML file packaged beside this service."""
    with (ROOT / name).open(encoding="utf-8") as source_file:
        return yaml.safe_load(source_file)


def read_source_yaml(name: str) -> dict[str, Any]:
    """Read a data file and attach its own filename to its provenance."""
    result = read_yaml(name)
    result["source"]["file"] = name
    return result


def parse_document(name: str) -> tuple[str, str, list[Section]]:
    """Read a document's version and source, then split numbered sections."""
    text = (ROOT / f"{name}.md").read_text(encoding="utf-8")
    front = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if front is None:
        raise ValueError(f"{name}.md has no YAML front matter")
    metadata = yaml.safe_load(front.group(1))
    version = str(metadata["version"])
    source = {**metadata["source"], "file": f"{name}.md"}
    body = text[front.end() :]
    matches = list(HEADING.finditer(body))
    sections = [
        Section(
            document=name,
            number=int(match.group(1)),
            title=match.group(2).strip(),
            content=body[
                match.start() : matches[index + 1].start()
                if index + 1 < len(matches)
                else len(body)
            ].strip(),
            source=source,
        )
        for index, match in enumerate(matches)
    ]
    return version, text, sections


def prepare() -> dict[str, Any]:
    """Load all structured files and split both documents once."""
    wording_version, wording, wording_sections = parse_document("policy_wording")
    manual_version, manual, manual_sections = parse_document("claims_manual")
    return {
        "data_dictionary": read_source_yaml("data_dictionary.yaml"),
        "glossary": read_source_yaml("glossary.yaml"),
        "plans": read_source_yaml("plans.yaml"),
        "claim_rules": read_source_yaml("claim_rules.yaml"),
        "reference_data": read_source_yaml("reference_data.yaml"),
        "documents": {
            "policy_wording": {
                "version": wording_version,
                "content": wording,
                "sections": wording_sections,
            },
            "claims_manual": {
                "version": manual_version,
                "content": manual,
                "sections": manual_sections,
            },
        },
    }


DATA = prepare()


def metadata(source: dict[str, str]) -> dict[str, str]:
    """Return the provenance fields attached to every context answer."""
    return {
        "file": source["file"],
        "system": source["system"],
        "owner": source["owner"],
        "reviewed": str(source["reviewed"]),
    }


def lookup_term(term: str) -> dict[str, Any]:
    """Find a defined policy term, regardless of letter case."""
    glossary = DATA["glossary"]
    match = next(
        (
            item
            for item in glossary["terms"]
            if item["term"].casefold() == term.strip().casefold()
        ),
        None,
    )
    if match is None:
        return {
            "term": term,
            "found": False,
            "known_terms": [item["term"] for item in glossary["terms"]],
            "sources": [metadata(glossary["source"])],
        }
    return {
        **match,
        "found": True,
        "sources": [metadata(glossary["source"])],
    }


def describe_fields(record: RecordName) -> dict[str, Any]:
    """Describe the fields in one of the agent's record types."""
    dictionary = DATA["data_dictionary"]
    entry = next(item for item in dictionary["records"] if item["record"] == record)
    return {**entry, "sources": [metadata(dictionary["source"])]}


def get_plan(plan: PlanName) -> dict[str, Any]:
    """Return a plan's limits, waiting periods, deductible and add-ons."""
    plans = DATA["plans"]
    entry = next(item for item in plans["plans"] if item["plan"] == plan)
    return {
        **entry,
        "deductible_applies_to": plans["deductible_applies_to"],
        "add_ons": plans["add_ons"],
        "sources": [metadata(plans["source"])],
    }


def get_claim_rules() -> dict[str, Any]:
    """Return the current rules claims operations applies to each claim."""
    rules = DATA["claim_rules"]
    return {**rules, "sources": [metadata(rules["source"])]}


def search_reference_data(query: str) -> dict[str, Any]:
    """Find outside facts containing every query word, regardless of case."""
    words = set(re.findall(r"\w+", query.casefold()))
    reference = DATA["reference_data"]
    matches = [
        {"topic": topic["topic"], "fact": fact, "source": metadata(reference["source"])}
        for topic in reference["topics"]
        for fact in topic["facts"]
        if words <= set(re.findall(r"\w+", fact.casefold()))
    ]
    return {
        "query": query,
        "facts": matches,
        "sources": [metadata(reference["source"])],
    }


def section_result(section: Section) -> dict[str, Any]:
    """Serialize a prepared section with its document provenance."""
    return {
        "document": section.document,
        "number": section.number,
        "title": section.title,
        "content": section.content,
        "source": metadata(section.source),
    }


def search_documents(query: str) -> dict[str, Any]:
    """Find policy and manual sections containing the query."""
    needle = query.strip().casefold()
    sections = [
        section_result(section)
        for document in DATA["documents"].values()
        for section in document["sections"]
        if needle in section.content.casefold()
    ]
    sources = [
        metadata(document["sections"][0].source)
        for document in DATA["documents"].values()
    ]
    return {"query": query, "sections": sections, "sources": sources}


def read_section(document: DocumentName, number: int) -> dict[str, Any]:
    """Read one numbered section from a policy or manual document."""
    sections = DATA["documents"][document]["sections"]
    match = next((section for section in sections if section.number == number), None)
    if match is None:
        raise ValueError(f"Section {number} was not found in {document}")
    result = section_result(match)
    result["document_title"] = (
        "Policy wording" if document == "policy_wording" else "Claims manual"
    )
    result["sources"] = [result["source"]]
    return result


def build_server() -> FastMCP:
    """Create a stateless MCP app with the seven read-only context tools."""
    server = FastMCP(
        "UnderCover context",
        host="127.0.0.1",
        port=8006,
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
    )
    server.tool()(lookup_term)
    server.tool()(describe_fields)
    server.tool()(get_plan)
    server.tool()(get_claim_rules)
    server.tool()(search_reference_data)
    server.tool()(search_documents)
    server.tool()(read_section)
    return server


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Handle one Function URL request with a fresh MCP lifespan."""
    app = build_server().streamable_http_app()
    return Mangum(app, lifespan="auto")(event, context)


def run() -> None:
    """Serve MCP locally on the development port."""
    build_server().run(transport="streamable-http")
