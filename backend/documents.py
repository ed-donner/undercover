"""The policy wording and the claims manual, split into sections the agent looks up.

Each `##` heading starts a section, with an id from the document's own numbering:
W5 is section 5 of the policy wording and M9 is section 9 of the claims manual.
A paragraph that opens with a bold title, such as **Wild animals.**, becomes an
entry of its own, such as M7.4, so the agent can read one note without the rest.

The goods each section names are marked with their goods type ids in brackets,
such as phones [G-PHONE], at the exact places the goods register lists, so a
claim's items can be matched to the wording by id rather than by name.
"""

import re
from dataclasses import dataclass, replace
from functools import cache

from backend.db import DATA, read_data

DOCUMENTS = {
    "W": ("Policy wording", "policy_wording.md"),
    "M": ("Claims manual", "claims_manual.md"),
}
# The sections each kind of claim needs, by document and title.
BENEFITS = {
    "trip_cancellation": [("W", "Trip Cancellation and Interruption")],
    "trip_interruption": [("W", "Trip Cancellation and Interruption")],
    "trip_delay": [
        ("W", "Trip Delay"),
        ("M", "Waiting periods"),
        ("M", "Delay on the way home"),
        ("M", "Reasonable accommodation"),
        ("M", "Consequential losses"),
        ("M", "Meals without receipts"),
    ],
    "baggage_delay": [("W", "Baggage Delay"), ("M", "Waiting periods")],
    "baggage": [
        ("W", "Baggage and Personal Effects"),
        ("M", "Unattended belongings"),
        ("M", "Vehicles"),
        ("M", "Pairs and sets"),
        ("M", "Wild animals"),
        ("M", "The value of information"),
    ],
    "passport": [("W", "Passport and Travel Documents")],
    "emergency_medical": [
        ("W", "Emergency Medical"),
        ("M", "Adventure sports"),
        ("M", "Pre-existing conditions"),
        ("M", "Treatment that can wait"),
    ],
}
EVERY_CLAIM = [
    ("W", "General exclusions"),
    ("M", "Documents and document requests"),
    ("M", "Working out the payout"),
]
REPEAT_CLAIMS = ("M", "Repeat claims")


@dataclass(frozen=True)
class Section:
    """One section of the wording or the manual."""

    section_id: str
    document: str
    title: str
    text: str

    @property
    def tokens(self) -> int:
        """Estimate the section's size in tokens, at four characters to a token."""
        return len(self.text) // 4


def split(prefix: str, document: str, text: str) -> list[Section]:
    """Split a document into its sections and its bold-titled notes."""
    preamble, *chunks = re.split(r"\n(?=## )", text.strip())
    title = preamble.splitlines()[0].removeprefix("# ")
    sections = [Section(f"{prefix}0", document, title, preamble)]
    for chunk in chunks:
        heading, _, body = chunk.partition("\n")
        number, title = heading.removeprefix("## ").split(". ", 1)
        paragraphs = body.strip().split("\n\n")
        notes = [p for p in paragraphs if p.startswith("**")]
        rest = [p for p in paragraphs if not p.startswith("**")]
        sections.append(
            Section(f"{prefix}{number}", document, title, "\n\n".join([heading, *rest]))
        )
        for n, note in enumerate(notes, start=1):
            note_title = note.removeprefix("**").split(".**", 1)[0]
            sections.append(
                Section(f"{prefix}{number}.{n}", document, note_title, note)
            )
    return sections


@cache
def index() -> dict[str, Section]:
    """Return every section of the wording and the manual, by id."""
    sections = [
        section
        for prefix, (document, name) in DOCUMENTS.items()
        for section in split(
            prefix, document, (DATA / name).read_text(encoding="utf-8")
        )
    ]
    by_id = {section.section_id: section for section in sections}
    for mark in read_data("goods_types.json")["document_ids"]:
        section = by_id[mark["section"]]
        by_id[mark["section"]] = replace(
            section, text=section.text.replace(mark["text"], mark["marked"], 1)
        )
    return by_id


def by_title(prefix: str, title: str) -> str:
    """Return the id of a section, found by its document and title."""
    return next(
        s.section_id
        for s in index().values()
        if s.section_id.startswith(prefix) and s.title == title
    )


def suggest(claim_type: str, add_ons: list[str], repeat_claim: bool) -> list[str]:
    """Suggest the sections a claim is likely to need, from its type and records."""
    wanted = BENEFITS[claim_type] + EVERY_CLAIM
    wanted += [("W", add_on) for add_on in add_ons]
    if repeat_claim:
        wanted.append(REPEAT_CLAIMS)
    return [by_title(prefix, title) for prefix, title in wanted]


def contents(suggested: list[str]) -> str:
    """List every section by id and title, one a line, marking the suggested ones."""
    return "\n".join(
        f"{s.section_id} {s.title}{' (suggested)' if s.section_id in suggested else ''}"
        for s in index().values()
    )
