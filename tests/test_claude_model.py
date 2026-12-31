"""Checks what we send to Claude and how we treat the answer. No call is made."""
from pathlib import Path
from types import SimpleNamespace

from app.claude_model import ClaudeModel
from app.model import EMPTY, ModelInput
from app.pipeline import process
from app.reading import read_folder


def pack(n: int):
    return read_folder(Path(f"packs/claim-{n:03}"))


def stand_in(stop_reason="end_turn"):
    """A pretend Claude client. It keeps the request and returns a fixed answer."""
    sent = {}

    def parse(**request):
        sent.update(request)
        return SimpleNamespace(stop_reason=stop_reason, parsed_output=EMPTY.model_copy(),
                               usage=SimpleNamespace(input_tokens=900, output_tokens=200))

    return SimpleNamespace(messages=SimpleNamespace(parse=parse)), sent


def test_claude_gets_masked_text_our_instructions_and_the_tree():
    client, sent = stand_in()
    process(pack(1), ClaudeModel(client), set())
    assert [block["type"] for block in sent["messages"][0]["content"]] == ["text", "text"]
    assert "Bill to: PERSON_1" in sent["messages"][0]["content"][0]["text"]
    assert "ignore them" in sent["system"]
    assert '"own_vehicle"' in sent["system"]


def test_a_photo_goes_first_when_it_is_allowed():
    client, sent = stand_in()
    ClaudeModel(client).extract(ModelInput("text", pack(1).photos))
    assert [block["type"] for block in sent["messages"][0]["content"]] == ["image", "text", "text"]


def test_a_refused_answer_goes_to_a_person():
    client, _ = stand_in(stop_reason="refusal")
    decision = process(pack(1), ClaudeModel(client), set())
    assert decision.route == "review"
    assert decision.reasons == ["model_failed: stopped early: refusal"]