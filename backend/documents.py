"""The policy wording and the claims manual, read one numbered section at a time."""

import sqlite3

from backend.models import Section, SectionSummary
from backend.records import NotFoundError, get_record

DOCUMENTS = ("policy_wording", "claims_manual")


def split_sections(text: str) -> list[Section]:
    """Split a Markdown document into its numbered `## N. Title` sections."""
    sections: list[Section] = []
    for chunk in text.split("\n## ")[1:]:
        heading = chunk.split("\n", 1)[0]
        number, title = heading.split(". ", 1)
        sections.append(Section(number=number, title=title, text=f"## {chunk.strip()}"))
    return sections


def document_sections(connection: sqlite3.Connection, document: str) -> list[Section]:
    """Return a document's sections, or raise NotFoundError for another name."""
    if document not in DOCUMENTS:
        raise NotFoundError(f"No document {document}")
    return split_sections(get_record(connection, "text", document))


def list_sections(
    connection: sqlite3.Connection, document: str
) -> list[SectionSummary]:
    """Return the number and title of each section of a document."""
    return [
        SectionSummary(number=s.number, title=s.title)
        for s in document_sections(connection, document)
    ]


def read_section(connection: sqlite3.Connection, document: str, number: str) -> Section:
    """Return one section of a document, or raise NotFoundError."""
    for section in document_sections(connection, document):
        if section.number == number:
            return section
    raise NotFoundError(f"No section {number} in {document}")
