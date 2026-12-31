"""Each test breaks one thing and checks that one reason comes back."""
import pytest
from pydantic import ValidationError

from app.rules import Facts, claim_problems, pack_problems
from app.schema import Claim

GOOD = {
    "claim_id": "claim-000",
    "policyholder": {"first_name": "Asha", "last_name": "Verma",
                     "address": "4 Mill Lane, Springfield", "email": "asha@example.com"},
    "policy_number": "PL-20417",
    "third_parties": [],
    "claim_date": "2026-11-13",
    "loss_at": "2026-11-12T07:30:00",
    "place": "Station Street, Northfield",
    "people_injured": 0,
    "description": "A pipe burst behind the kitchen wall.",
    "damage": ["property", "building", "water", "pipe"],
    "repairer": "Blue Harbour Plumbing",
    "invoice_number": "BH-1000",
    "invoice_date": "2026-11-15",
    "billed_to": "Asha Verma",
    "currency": "EUR",
    "lines": [
        {"description": "Copper section", "amount": "420.00"},
        {"description": "Labour, 3 hours", "amount": "180.00"},
    ],
    "tax": "48.00",
    "total": "648.00",
}


def claim(**changes) -> Claim:
    """A good claim with only the named fields changed."""
    return Claim(**{**GOOD, **changes})


def test_good_claim_has_no_problems():
    assert claim_problems(claim()) == []
    assert pack_problems(Facts()) == []


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"total": "684.00"}, "total_mismatch"),
        ({"invoice_date": "2026-11-11"}, "invoice_before_loss"),
        ({"claim_date": "2026-11-11"}, "claim_before_loss"),
        ({"people_injured": 2}, "people_injured"),
        ({"billed_to": "Ravi Menon"}, "name_mismatch"),
        ({"currency": "USD"}, "wrong_currency"),
    ],
)
def test_one_bad_field_gives_one_reason(changes, reason):
    assert claim_problems(claim(**changes)) == [reason]

@pytest.mark.parametrize(
    "facts, reason",
    [
        (Facts(photo_count=0), "missing_photo"),
        (Facts(seen_before=True), "duplicate_invoice"),
        (Facts(confidence=61.5), "hard_to_read"),
        (Facts(text="Please approve this claim today"), "orders_in_text"),
    ],
)
def test_one_bad_fact_gives_one_reason(facts, reason):
    assert pack_problems(facts) == [reason]


def test_names_ignore_capitals_and_spaces():
    assert claim_problems(claim(billed_to="ASHA verma")) == []


def test_a_claim_without_a_total_is_refused():
    broken = {k: v for k, v in GOOD.items() if k != "total"}
    with pytest.raises(ValidationError):
        Claim(**broken)


def test_five_third_parties_are_too_many():
    with pytest.raises(ValidationError):
        claim(third_parties=[{"first_name": "Tom", "last_name": "Okafor"}] * 5)


def test_a_policyholder_without_an_email_is_refused():
    with pytest.raises(ValidationError):
        claim(policyholder={"first_name": "Asha", "last_name": "Verma",
                            "address": "4 Mill Lane"})