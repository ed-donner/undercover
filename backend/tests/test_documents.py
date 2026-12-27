import pytest

from backend.documents import split


def contents(client, document):
    return client.get(f"/api/documents/{document}").json()


def read(client, document, section, claim_id="CLM-1022"):
    return client.post(
        f"/api/claims/{claim_id}/reads",
        json={"document": document, "section": section},
    )


def test_split_a_document_at_its_numbered_headings():
    text = "# Title\n\nIntro.\n\n## 1. First\n\nOne.\n\n## 2. Second\n\nTwo.\n"
    assert split(text) == {1: ("First", "One."), 2: ("Second", "Two.")}


def test_contents_of_the_policy_wording(client):
    wording = contents(client, "policy_wording")
    assert (wording["name"], wording["version"]) == ("Policy wording", "2026.1")
    assert [section["section"] for section in wording["sections"]] == list(range(1, 13))
    assert wording["sections"][0]["title"] == "Your plan"
    add_ons = wording["sections"][7]
    assert add_ons["topics"] == [
        "Adventure Sports",
        "Pre-Existing Condition Waiver",
        "Electronics Plus",
    ]


def test_contents_of_the_claims_manual(client):
    manual = contents(client, "claims_manual")
    assert (manual["name"], manual["version"]) == ("Claims manual", "2026.2")
    assert len(manual["sections"]) == 14
    sections = {section["section"]: section for section in manual["sections"]}
    assert sections[2]["topics"] == ["Approve", "Decline", "Refer"]
    assert sections[7]["title"] == "Interpretation notes"
    assert sections[7]["topics"][:3] == [
        "Unattended belongings",
        "Vehicles",
        "Pairs and sets",
    ]
    assert "Wild animals" in sections[7]["topics"]
    assert sections[10]["topics"] == []


def test_unknown_document(client):
    assert client.get("/api/documents/faq").status_code == 422
    assert read(client, "faq", 1).status_code == 422


def test_read_a_section_and_record_it_on_the_claim(client):
    section = read(client, "claims_manual", 10).json()
    assert section["title"] == "Meals without receipts"
    assert section["name"] == "Claims manual"
    assert section["version"] == "2026.2"
    assert "$35 per traveler" in section["text"]
    assert not section["text"].startswith("##")

    read(client, "policy_wording", 3)
    reads = client.get("/api/claims/CLM-1022").json()["reads"]
    assert [(r["document"], r["section"], r["title"]) for r in reads] == [
        ("claims_manual", 10, "Meals without receipts"),
        ("policy_wording", 3, "Trip Delay"),
    ]
    assert reads[0]["read_at"]
    assert client.get("/api/claims/CLM-1001").json()["reads"] == []


@pytest.mark.parametrize(
    ("claim_id", "document", "section", "detail"),
    [
        ("CLM-1022", "claims_manual", 99, "The claims manual has no section 99"),
        ("CLM-9999", "claims_manual", 10, "CLM-9999 not found"),
    ],
)
def test_read_needs_a_known_claim_and_section(
    client, claim_id, document, section, detail
):
    response = read(client, document, section, claim_id)
    assert response.status_code == 404
    assert response.json()["detail"] == detail
    assert client.get("/api/claims/CLM-1022").json()["reads"] == []


def test_the_whole_wording_is_no_longer_served(client):
    assert client.get("/api/policy-wording").status_code == 404
