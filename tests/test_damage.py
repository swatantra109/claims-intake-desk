"""The damage tree: what may follow what, and when a path is finished."""
import pytest
from pydantic import ValidationError

from app.damage import is_complete, next_options
from tests.test_rules import claim


def test_each_answer_decides_the_next_options():
    assert next_options("property", "building", "water") == ["roof", "window", "pipe", "unknown"]
    assert next_options("property", "building", "fire") == []


@pytest.mark.parametrize(
    "path, finished",
    [
        (["property", "building", "water", "pipe"], True),
        (["vehicle", "own_vehicle", "collision"], True),
        (["property", "building", "water"], False),  # one question is still open
        (["vehicle", "own_vehicle", "water"], False),  # not allowed under this type
        (["property", "building", "fire", "pipe"], False),  # one answer too many
        ([], False),
    ],
)
def test_only_a_finished_and_allowed_path_counts(path, finished):
    assert is_complete(path) is finished


def test_a_claim_with_a_forbidden_path_is_refused():
    with pytest.raises(ValidationError):
        claim(damage=["vehicle", "own_vehicle", "water"])