"""The policy wording and the claims manual, split into numbered sections."""

import re

from backend import db

DOCUMENTS = {
    "policy-wording": ("policy_wording.md", "Policy wording"),
    "claims-manual": ("claims_manual.md", "Claims manual"),
}


def sections(document: str) -> list[dict[str, str]]:
    """Split a document at its numbered level-two headings."""
    text = (db.DATA / DOCUMENTS[document][0]).read_text()
    found = []
    for part in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = part.partition("\n")
        number, _, title = heading.partition(". ")
        found.append({"number": number, "title": title, "text": body.strip()})
    return found
