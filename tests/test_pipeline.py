"""The whole path, with no AI and no cost."""
from pathlib import Path

import pytest

from app.model import EMPTY, ModelInput, OffModel, PatternModel, Reading
from app.pipeline import process
from app.reading import read_folder


def pack(n: int):
    return read_folder(Path(f"packs/claim-{n:03}"))


def test_good_claim_goes_straight_through():
    assert process(pack(1), PatternModel(), set()).route == "ready"


def test_the_same_invoice_twice_goes_to_a_person():
    seen = set()
    process(pack(1), PatternModel(), seen)
    assert process(pack(26), PatternModel(), seen).reasons == ["duplicate_invoice"]


def test_other_words_defeat_the_patterns_but_a_person_catches_it():
    assert process(pack(4), PatternModel(), set()).reasons == ["check_damage"]


def test_off_switch_sends_everything_to_a_person():
    assert process(pack(1), OffModel(), set()).route == "review"


PACKS = sorted(Path("packs").glob("claim-*"))


class Spy:
    """A model that keeps what it was given."""

    def extract(self, given: ModelInput) -> Reading:
        self.given = given
        return Reading(EMPTY.model_copy(), "spy")


@pytest.mark.parametrize("folder", PACKS, ids=lambda folder: folder.name)
def test_no_pack_shows_a_personal_detail_to_the_model(folder):
    pack, spy = read_folder(folder), Spy()
    process(pack, spy, set())
    if not pack.invoice_text.strip():  # the blurred scan never reaches the model at all
        assert not hasattr(spy, "given")
        return
    seen = spy.given.text.casefold()
    for person in [pack.form.policyholder, *pack.form.third_parties]:
        for detail in (person.name, person.address, person.email, pack.form.policy_number):
            assert detail.casefold() not in seen
    assert spy.given.photos == []


def test_another_name_on_the_invoice_is_covered_and_still_caught():
    spy = Spy()
    process(pack(27), spy, set())
    assert "Bill to: PERSON_2" in spy.given.text and "Julia" not in spy.given.text
    assert process(pack(27), PatternModel(), set()).reasons == ["name_mismatch"]

class Guesser:
    """Reads the invoice like the patterns, but always says water from a pipe."""

    def __init__(self, evidence):
        self.evidence = evidence

    def extract(self, given: ModelInput) -> Reading:
        reading = PatternModel().extract(given)
        reading.found.damage = ["property", "building", "water", "pipe"]
        reading.found.damage_evidence = self.evidence
        return reading


@pytest.mark.parametrize("evidence", [None, "", "Copper section", "a pipe burst"])
def test_a_guess_without_the_customers_words_goes_to_a_person(evidence):
    assert process(pack(22), Guesser(evidence), set()).reasons == ["check_damage"]


def test_a_real_quote_goes_through_whatever_its_capitals_and_full_stop():
    assert process(pack(1), Guesser("a pipe BURST behind the kitchen wall"), set()).route == "ready"