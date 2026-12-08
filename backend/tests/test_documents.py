from backend.documents import split_sections


def test_split_sections_drops_the_preamble():
    sections = split_sections(
        "# Title\n\nIntro\n\n## 1. First\n\nOne.\n\n## 2. Second\n\nTwo.\n"
    )
    assert [(s.number, s.title) for s in sections] == [("1", "First"), ("2", "Second")]
    assert sections[0].text == "## 1. First\n\nOne."


def test_list_manual_sections(client):
    sections = client.get("/api/documents/claims_manual/sections").json()
    assert len(sections) == 14
    assert sections[0] == {"number": "1", "title": "Purpose and scope"}


def test_read_manual_section(client):
    section = client.get("/api/documents/claims_manual/sections/9").json()
    assert section["title"] == "Repeat claims"
    assert section["text"].startswith("## 9. Repeat claims")
    assert "third claim within any 12 month period" in section["text"]
    assert "Meals without receipts" not in section["text"]


def test_read_wording_section(client):
    section = client.get("/api/documents/policy_wording/sections/10").json()
    assert section["text"].startswith("## 10. How we work out your payment")


def test_unknown_section_or_document(client):
    assert client.get("/api/documents/claims_manual/sections/99").status_code == 404
    assert client.get("/api/documents/evals/sections").status_code == 404
    assert client.get("/api/documents/evals/sections/1").status_code == 404
