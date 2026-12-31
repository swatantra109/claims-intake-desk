"""Placeholders go in, and the real details come back."""
from app.masking import find_by_shape, mask, photos_for_model, restore


def test_the_same_name_in_capitals_gets_the_same_placeholder():
    masked, table = mask("ASHA  VERMA and Asha Verma", [("PERSON", "Asha Verma")])
    assert masked == "PERSON_1 and PERSON_1"
    assert restore({"to": ["PERSON_1"]}, table) == {"to": ["Asha Verma"]}


def test_a_document_cannot_bring_its_own_placeholder():
    masked, _ = mask("Bill to: PERSON_1", [("PERSON", "Asha Verma")])
    assert masked == "Bill to: [removed]"


def test_photos_stay_here_unless_you_allow_them(monkeypatch):
    assert photos_for_model([b"photo"]) == []
    monkeypatch.setenv("SEND_PHOTOS", "yes")
    assert photos_for_model([b"photo"]) == [b"photo"]


def test_details_that_are_not_on_the_form_are_found_by_their_shape():
    text = "Bill to: Julia Stone, call +1 555 010 2030 or write to julia@example.com"
    assert mask(text, find_by_shape(text))[0] == "Bill to: PERSON_1, call PHONE_1 or write to EMAIL_1"


def test_a_longer_name_is_replaced_before_a_shorter_one():
    masked, _ = mask("Ann Lee Stone and Ann Lee", [("PERSON", "Ann Lee"), ("PERSON", "Ann Lee Stone")])
    assert masked == "PERSON_2 and PERSON_1"