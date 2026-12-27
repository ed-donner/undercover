"""The policy wording and the claims manual, read section by section."""

import re

from fastapi import APIRouter, HTTPException

from backend.models import Contents, DocumentName, Section, SectionSummary
from backend.seed import DATA, read

COMPANY = read("company.json")
NAMES: dict[DocumentName, str] = {
    "policy_wording": "Policy wording",
    "claims_manual": "Claims manual",
}
VERSIONS: dict[DocumentName, str] = {
    "policy_wording": COMPANY["policy_wording_version"],
    "claims_manual": COMPANY["claims_manual_version"],
}
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)
TOPIC = re.compile(r"^\*\*([^*]+?)\.?\*\*", re.MULTILINE)

router = APIRouter()


def split(text: str) -> dict[int, tuple[str, str]]:
    """Split a document at its numbered headings into each section's title and text."""
    parts = HEADING.split(text)[1:]
    return {
        int(number): (title, body.strip())
        for number, title, body in zip(
            parts[::3], parts[1::3], parts[2::3], strict=True
        )
    }


SECTIONS = {
    document: split((DATA / f"{document}.md").read_text(encoding="utf-8"))
    for document in NAMES
}


def section(document: DocumentName, number: int) -> Section:
    """Return one section of a document, or answer 404."""
    if number not in SECTIONS[document]:
        raise HTTPException(
            404, f"The {NAMES[document].lower()} has no section {number}"
        )
    title, text = SECTIONS[document][number]
    return Section(
        document=document,
        section=number,
        name=NAMES[document],
        version=VERSIONS[document],
        title=title,
        text=text,
    )


@router.get("/api/documents/{document}", operation_id="get_contents")
def get_contents(document: DocumentName) -> Contents:
    """List the sections of the policy wording or the claims manual and their topics."""
    return Contents(
        document=document,
        name=NAMES[document],
        version=VERSIONS[document],
        sections=[
            SectionSummary(section=number, title=title, topics=TOPIC.findall(text))
            for number, (title, text) in SECTIONS[document].items()
        ],
    )
