from agent import detective
from agent.tests.stubs import say, stub

SECTIONS = [
    {
        "section_id": "W3",
        "document": "Policy wording",
        "title": "Trip Delay",
        "text": "## 3",
    },
    {
        "section_id": "M5",
        "document": "Claims manual",
        "title": "Documents",
        "text": "## 5",
    },
    {
        "section_id": "M7.4",
        "document": "Claims manual",
        "title": "Wild animals",
        "text": "**",
    },
]


def test_the_library_heads_each_section_with_its_id():
    assert detective.library(SECTIONS[:2]) == (
        "[W3] Policy wording, Trip Delay\n## 3\n\n[M5] Claims manual, Documents\n## 5"
    )


def test_only_known_sections_are_kept_once_each_in_order():
    model = stub(say("M5, W3, M5, X9, M7.4 and W99. Also W3."))
    chosen, reply = detective.choose(model, "Choose.", SECTIONS, {"claim": {}})
    assert chosen == ["M5", "W3", "M7.4"]
    assert reply.text.startswith("M5, W3")


def test_a_reply_with_no_sections_chooses_none():
    chosen, _ = detective.choose(stub(say("Elementary.")), "Choose.", SECTIONS, {})
    assert chosen == []
