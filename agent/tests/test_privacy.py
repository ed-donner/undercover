from agent.privacy import Masker


def test_the_same_name_gets_the_same_token():
    masker = Masker()
    text = masker.mask_text("Guest: Maya Patel. Paid by Tom Becker.")
    maya, tom = masker.tokens["Maya Patel"], masker.tokens["Tom Becker"]
    assert maya != tom
    assert text == f"Guest: {maya}. Paid by {tom}."
    assert masker.mask_text("Passenger Maya Patel was rebooked.") == (
        f"Passenger {maya} was rebooked."
    )


def test_contact_and_card_details_are_masked():
    masker = Masker()
    text = masker.mask_text(
        "Write to maya.patel@example.com. Card 4111 1111 1111 1111 was charged."
    )
    assert "maya.patel@example.com" not in text
    assert "4111" not in text
    assert "<EMAIL_ADDRESS_1>" in text
    assert "<CREDIT_CARD_1>" in text


def test_dates_places_amounts_and_ids_stay():
    masker = Masker()
    text = "On June 18, 2026 in Rome, Italy, CLM-1013 claimed $245.00 for POL-2001."
    assert masker.mask_text(text) == text


def test_json_keeps_its_keys_and_numbers():
    masker = Masker()
    data = {"travelers": ["Maya Patel"], "trip_cost": 3100.0, "name": "Maya Patel"}
    assert masker.mask(data) == {
        "travelers": ["<PERSON_1>"],
        "trip_cost": 3100.0,
        "name": "<PERSON_1>",
    }


def test_unmask_puts_the_real_values_back():
    masker = Masker()
    masker.mask_text("Passenger Maya Patel")
    assert masker.unmask("<PERSON_1> was delayed 13 hours.") == (
        "Maya Patel was delayed 13 hours."
    )
