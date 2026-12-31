"""Each AWS step, run on the Mac against the pretend AWS."""
import json
import traceback

import pytest

from app import handlers
from app.places import find_places
from app.textract import to_amount


def run(claim_id: str) -> dict:
    """The steps in the workflow's order."""
    event = {"claim_id": claim_id}
    for step in (handlers.read, handlers.mask, handlers.extract, handlers.check):
        event = step(event, None)
    return event


def test_a_good_claim_is_ready_and_every_value_has_a_place(aws, upload):
    claim_id = upload(1)
    assert run(claim_id) == {"claim_id": "claim-001", "route": "ready"}
    result = aws.load(claim_id, "result")
    assert result["places"]["total"]["text"] == "Total: EUR 1078.65"
    assert aws.get_status(claim_id)["status"] == "ready"


def test_a_retry_is_not_a_duplicate_but_a_second_claim_is(aws, upload):
    assert run(upload(1))["route"] == "ready"
    assert run("claim-001")["route"] == "ready"  # the same claim again
    assert run(upload(26))["route"] == "review"  # another claim, same invoice
    assert aws.load("claim-026", "result")["reasons"] == ["duplicate_invoice"]


def test_a_blurred_scan_and_hidden_orders_go_to_a_person(aws, upload):
    run(upload(28))
    assert "hard_to_read" in aws.load("claim-028", "result")["reasons"]
    run(upload(30))
    assert aws.load("claim-030", "result")["reasons"] == ["orders_in_text"]


def test_a_made_up_value_is_caught(aws, upload):
    claim_id = upload(1)
    event = handlers.extract(handlers.mask(handlers.read({"claim_id": claim_id}, None), None), None)
    answer = aws.load(claim_id, "extract")
    answer["found"]["repairer"] = "Nobody Repairs"
    aws.save(claim_id, "extract", answer)
    handlers.check(event, None)
    assert aws.load(claim_id, "result")["reasons"] == ["not_on_page_repairer"]


@pytest.mark.parametrize("quote, reasons", [
    ("Copper section", ["check_damage"]),  # stands on the invoice, not in the customer's words
    ("PERSON_1 heard a pipe burst", []),  # the name comes back before the words are compared
])
def test_the_damage_needs_the_customers_own_words(aws, upload, quote, reasons):
    claim_id = upload(1)
    form = aws.table.get_item(Key={"pk": f"form#{claim_id}"})["Item"]
    form["form"]["description"] = "Ravi Menon heard a pipe burst in the kitchen."
    aws.table.put_item(Item=form)
    event = handlers.extract(handlers.mask(handlers.read({"claim_id": claim_id}, None), None), None)
    assert "PERSON_1 heard a pipe burst" in aws.load(claim_id, "masked")["text"]
    answer = aws.load(claim_id, "extract")
    answer["found"]["damage_evidence"] = quote
    aws.save(claim_id, "extract", answer)
    handlers.check(event, None)
    assert aws.load(claim_id, "result")["reasons"] == reasons


def test_two_readers_must_agree_on_the_total(aws, upload):
    claim_id = upload(1)
    event = handlers.extract(handlers.mask(handlers.read({"claim_id": claim_id}, None), None), None)
    page = aws.load(claim_id, "read")
    page["textract_total"] = "1087.65"
    aws.save(claim_id, "read", page)
    handlers.check(event, None)
    assert aws.load(claim_id, "result")["reasons"] == ["readers_disagree"]


def test_names_are_covered_for_the_model_and_the_log_and_come_back(aws, upload, capsys):
    run(upload(1))
    assert "Ravi" not in capsys.readouterr().out
    assert "Ravi" not in aws.load("claim-001", "masked")["text"]
    assert aws.load("claim-001", "extract")["found"]["billed_to"] == "PERSON_1"
    assert aws.load("claim-001", "result")["found"]["billed_to"] == "Ravi Menon"


def test_without_masked_text_the_model_is_never_called(aws, upload):
    handlers.read({"claim_id": upload(1)}, None)
    with pytest.raises(KeyError):
        handlers.extract({"claim_id": "claim-001"}, None)


def test_the_event_holds_only_the_claim_number(upload, sent):
    upload(1)
    assert json.loads(sent[0]["Detail"]) == {"claim_id": "claim-001"}


@pytest.mark.parametrize("printed", ["EUR 1106.19", "1,106.19", "1.106,19 €", "€ 1 106,19", "1106,19"])
def test_an_amount_is_read_in_every_way_of_writing_it(printed):
    assert to_amount(printed) == "1106.19"


def test_an_amount_with_a_comma_is_found_on_the_page():
    lines = [{"text": "Amount due 1.106,19 EUR", "confidence": 99.0}]
    assert find_places({"total": "1106.19"}, lines)["total"] == lines[0]


def test_an_error_never_quotes_a_personal_detail(aws, upload):
    claim_id = upload(1)
    form = aws.table.get_item(Key={"pk": f"form#{claim_id}"})["Item"]
    del form["form"]["policyholder"]["email"]  # now it no longer fits the format
    aws.table.put_item(Item=form)
    handlers.read({"claim_id": claim_id}, None)
    with pytest.raises(ValueError) as caught:
        handlers.mask({"claim_id": claim_id}, None)
    assert "Ravi" not in "".join(traceback.format_exception(caught.value))