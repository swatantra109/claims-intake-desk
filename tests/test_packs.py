
"""The answer keys must be sound before we trust any score."""
import json
from pathlib import Path

from pydantic import ValidationError

from app.schema import Claim

KEYS = [json.loads(p.read_text()) for p in sorted(Path("answers").glob("claim-*.json"))]


def test_every_answer_key_is_a_claim_except_the_unclear_one():
    refused = []
    for key in KEYS:
        try:
            Claim(**key["claim"])
        except ValidationError:
            refused.append(key["reason"])
    assert len(KEYS) == 30 and refused == ["check_damage"]


def test_ten_packs_are_bad_each_for_its_own_reason():
    reasons = [key["reason"] for key in KEYS if key["route"] == "review"]
    assert len(reasons) == len(set(reasons)) == 10