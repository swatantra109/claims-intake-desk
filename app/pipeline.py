"""One claim from start to finish: mask, ask the model, put back, check, route."""
import re
from dataclasses import dataclass

from pydantic import ValidationError

from app.masking import find_by_shape, known_details, mask, photos_for_model, restore, text_for_model
from app.model import EMPTY, Extraction, ModelFailed, ModelInput, ModelStep, Reading
from app.reading import Pack
from app.rules import Facts, claim_problems, pack_problems
from app.schema import Claim, ClaimForm


@dataclass
class Decision:
    """Where the claim goes, and every reason why."""
    claim_id: str
    route: str  # "ready" or "review"
    reasons: list[str]
    reading: Reading


def build_claim(form: ClaimForm, found: Extraction) -> tuple[Claim | None, list[str]]:
    """Join the form and what was read, or say which fields stopped it."""
    try:
        return Claim(**form.model_dump(), **found.model_dump(exclude={"photo_damage", "damage_evidence"})), []
    except ValidationError as error:
        return None, sorted({f"check_{e['loc'][0]}" for e in error.errors()})


def is_quoted(quote: str | None, story: str) -> bool:
    """True when the quote stands word for word in what the customer wrote."""
    words, story_words = (" ".join(re.findall(r"\w+", t.casefold())) for t in (quote or "", story))
    return bool(words) and f" {words} " in f" {story_words} "


def check(form: ClaimForm, reading: Reading, facts: Facts) -> Decision:
    """Run every rule. One reason is enough to need a person."""
    claim, reasons = build_claim(form, reading.found)
    if "check_damage" not in reasons and not is_quoted(reading.found.damage_evidence, form.description):
        reasons.append("check_damage")  # a guess: nothing the customer wrote supports it
    if claim:
        reasons += claim_problems(claim)
    reasons += pack_problems(facts)
    return Decision(form.claim_id, "review" if reasons else "ready", reasons, reading)


def invoice_key(found: Extraction) -> str:
    """The same business and invoice number always give the same key."""
    return f"{found.repairer}#{found.invoice_number}".casefold()


def process(pack: Pack, model: ModelStep, seen: set[str]) -> Decision:
    """Take one pack through the whole path. `seen` remembers earlier invoices."""
    text = text_for_model(pack.form, pack.invoice_text)
    masked, table = mask(text, known_details(pack.form) + find_by_shape(text))
    try:
        if pack.invoice_text.strip():
            reading = model.extract(ModelInput(masked, photos_for_model(pack.photos)))
        else:  # a scan without text: we can't mask a picture, so a person reads it
            reading = Reading(EMPTY, "none")
    except ModelFailed as error:
        return Decision(pack.form.claim_id, "review", [f"model_failed: {error}"], Reading(EMPTY, "failed"))
    reading.found = Extraction(**restore(reading.found.model_dump(), table))
    key = invoice_key(reading.found)
    known = reading.found.invoice_number is not None
    facts = Facts(len(pack.photos), known and key in seen, pack.confidence, text)
    if known:
        seen.add(key)
    return check(pack.form, reading, facts)