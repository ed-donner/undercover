import json
import re
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import documents
from backend.db import DATA
from backend.main import earlier_claims_in_12_months


def test_the_index_has_every_section_and_note():
    index = documents.index()
    for prefix, count in (("W", 12), ("M", 14)):
        for number in range(1, count + 1):
            assert f"{prefix}{number}" in index
    assert index["M7.4"].title == "Wild animals"
    assert index["M7.4"].document == "Claims manual"
    assert index["M6.1"].title == "Worked example 1"
    assert index["W8.3"].title == "Electronics Plus"
    assert index["W3"].title == "Trip Delay"
    assert index["W3"].tokens == len(index["W3"].text) // 4
    assert index["W3"].text.startswith("## 3. Trip Delay")


def test_the_index_loses_nothing():
    for prefix, (_, name) in documents.DOCUMENTS.items():
        original = (DATA / name).read_text(encoding="utf-8")
        split = " ".join(
            s.text for s in documents.index().values() if s.section_id[0] == prefix
        )
        unmarked = re.sub(r" \[[GF]-[A-Z-]+\]", "", split)
        assert Counter(unmarked.split()) == Counter(original.split())


def test_goods_are_marked_with_their_type_ids():
    index = documents.index()
    assert index["W8.3"].text.endswith(
        "Electronics are phones [G-PHONE], tablets [G-TABLET], laptops [G-LAPTOP],"
        " cameras [G-CAMERA] and their lenses [G-CAMERA-LENS], e-readers [G-EREADER]"
        " and smartwatches [G-SMARTWATCH]."
    )
    assert "[G-HEADPHONES]" not in index["W8.3"].text
    assert "a suit [G-SUIT]" in index["M7.3"].text
    assert "Cash [G-CASH] above $100." in index["W5"].text


def test_the_goods_register_fits_the_claims_and_the_documents():
    register = json.loads((DATA / "goods_types.json").read_text(encoding="utf-8"))
    types = {t["id"] for t in register["types"]}
    families = {f["id"] for f in register["families"]}
    assert all(t["family"] in families for t in register["types"])
    claims = json.loads((DATA / "claims.json").read_text(encoding="utf-8"))
    goods = {"clothing", "electronics", "luggage", "personal_item", "toiletries"}
    for claim in claims:
        entered = register["claim_items"].get(claim["claim_id"], {})
        descriptions = {item["description"] for item in claim["items"]}
        assert set(entered) <= descriptions, claim["claim_id"]
        for item in claim["items"]:
            if item["category"] in goods:
                assert entered[item["description"]], item["description"]
                assert set(entered[item["description"]]) <= types
    for mark in register["document_ids"]:
        marked = re.findall(r"\[([GF]-[A-Z-]+)\]", mark["marked"])
        assert marked
        assert set(marked) <= types | families
        assert re.sub(r" \[[GF]-[A-Z-]+\]", "", mark["marked"]) == mark["text"]
        assert mark["marked"] in documents.index()[mark["section"]].text


def test_items_carry_their_goods_types(client: TestClient):
    items = client.get("/api/claims/CLM-1021").json()["items"]
    assert [i["goods_types"] for i in items] == [
        ["G-HEADPHONES"],
        ["G-EREADER"],
        ["G-GAME-CONSOLE"],
        ["G-TOTE-BAG"],
    ]
    meals = client.get("/api/claims/CLM-1025").json()["items"]
    assert {tuple(i["goods_types"]) for i in meals} == {()}


def test_list_goods_types(client: TestClient):
    register = client.get("/api/goods-types").json()
    phone = next(t for t in register["types"] if t["id"] == "G-PHONE")
    assert phone["family"] == "F-DEVICES"
    assert "G-HEADPHONES" in phone["description"]
    assert {f["id"] for f in register["families"]} >= {"F-DEVICES", "F-CLOTHING"}


def test_suggestions_follow_the_claim_and_its_records():
    suggested = documents.suggest("baggage", ["Electronics Plus"], repeat_claim=True)
    assert suggested[0] == "W5"
    assert {"M7.4", "W9", "M5", "M6", "W8.3", "M9"} <= set(suggested)
    assert "M9" not in documents.suggest("passport", [], repeat_claim=False)


def test_earlier_claims_in_12_months():
    history = [
        {"claim_id": "CLM-1", "filed_on": "2025-06-01"},
        {"claim_id": "CLM-2", "filed_on": "2025-12-01"},
        {"claim_id": "CLM-3", "filed_on": "2026-05-01"},
        {"claim_id": "CLM-4", "filed_on": "2026-07-01"},
    ]
    assert earlier_claims_in_12_months(history, "2026-06-15") == ["CLM-2", "CLM-3"]


def test_the_claim_file(client: TestClient):
    file = client.get("/api/claims/CLM-1001/file").json()
    assert file["claim"]["claim_id"] == "CLM-1001"
    assert file["policy"]["plan_details"]["name"] == "UnderCover Premium"
    assert file["history"]["previous_claims"][0]["claim_id"] == "CLM-0412"
    assert "email" not in json.dumps(file)
    assert file["facts"] == {
        "days_from_incident_to_filing": 6,
        "filing_window_days": 90,
        "earlier_claims_filed_in_the_12_months_before": [],
    }
    assert {"W3", "M5", "M6", "M10"} <= set(file["suggested_sections"])
    assert "M9" not in file["suggested_sections"]
    assert "W3 Trip Delay (suggested)" in file["contents"].splitlines()
    assert "M7.4 Wild animals" in file["contents"].splitlines()


def test_a_third_claim_in_12_months_suggests_the_repeat_claims_section(
    client: TestClient,
):
    file = client.get("/api/claims/CLM-1019/file").json()
    assert len(file["facts"]["earlier_claims_filed_in_the_12_months_before"]) == 2
    assert "M9" in file["suggested_sections"]


def test_an_add_on_suggests_its_section(client: TestClient):
    assert (
        "W8.3" in client.get("/api/claims/CLM-1009/file").json()["suggested_sections"]
    )


def test_claim_files_are_small(client: TestClient):
    sizes = [
        len(json.dumps(client.get(f"/api/claims/{c['claim_id']}/file").json())) // 4
        for c in client.get("/api/claims").json()
    ]
    assert sum(sizes) / len(sizes) < 2000


def test_read_sections(client: TestClient):
    response = client.post(
        "/api/claims/CLM-1001/sections",
        json={"thread_id": "t1", "section_ids": ["W3", "M7.8"]},
    )
    sections = response.json()["sections"]
    assert [s["section_id"] for s in sections] == ["W3", "M7.8"]
    assert sections[1]["title"] == "Consequential losses"
    assert sections[1]["text"].startswith("**Consequential losses.**")
    read = client.get("/api/claims/CLM-1001").json()["sections_read"]
    assert [(r["section_id"], r["title"], r["thread_id"]) for r in read] == [
        ("W3", "Trip Delay", "t1"),
        ("M7.8", "Consequential losses", "t1"),
    ]
    assert read[0]["document"] == "Policy wording"


def test_an_unknown_section_is_not_found_and_not_recorded(client: TestClient):
    response = client.post(
        "/api/claims/CLM-1001/sections",
        json={"thread_id": "t1", "section_ids": ["W3", "W99"]},
    )
    assert response.status_code == 404
    assert "W99" in response.json()["detail"]
    assert client.get("/api/claims/CLM-1001").json()["sections_read"] == []
    sections = {"thread_id": "t1", "section_ids": ["W3"]}
    assert (
        client.post("/api/claims/CLM-9999/sections", json=sections).status_code == 404
    )


def test_the_index_never_reads_the_evaluation_sets(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    read: list[Path] = []
    original = Path.read_text

    def spy(self: Path, *args: object, **kwargs: object) -> str:
        read.append(self)
        return original(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", spy)
    documents.index.cache_clear()
    documents.index()
    client.get("/api/claims/CLM-1001/file")
    assert {path.name for path in read} == {
        "policy_wording.md",
        "claims_manual.md",
        "goods_types.json",
    }
    assert all(path.parent == DATA for path in read)


def test_list_every_section_in_full(client: TestClient):
    sections = client.get("/api/sections").json()
    assert len(sections) == len(documents.index())
    by_id = {s["section_id"]: s for s in sections}
    assert by_id["M7.4"] == {
        "section_id": "M7.4",
        "document": "Claims manual",
        "title": "Wild animals",
        "text": documents.index()["M7.4"].text,
    }
