"""The model step, behind one interface.

The rest of the app only calls get_model().extract(given). Which provider
answers is a setting, so changing it never changes the app.
"""
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, Field


@dataclass
class ModelInput:
    """The only things that ever leave for a model: masked text, and photos if allowed."""
    text: str
    photos: list[bytes] = field(default_factory=list)


class ReadLine(BaseModel):
    """One invoice row as printed. Amounts stay text until our code checks them."""
    description: str
    amount: str = Field(description="Digits and a dot only, for example 1106.19")


class Extraction(BaseModel):
    """What the model must return. None means: not visible in the documents."""
    damage_evidence: str | None = Field(description="The customer's own words that show the cause, copied exactly")
    damage: list[str] = Field(description="Your path through the damage tree. Empty if unclear")
    repairer: str | None = Field(description="Business that issued the invoice")
    invoice_number: str | None
    invoice_date: str | None = Field(description="As YYYY-MM-DD")
    billed_to: str | None = Field(description="Customer named on the invoice")
    currency: str | None = Field(description="Three-letter code, for example EUR")
    lines: list[ReadLine]
    tax: str | None = Field(description="Digits and a dot only")
    total: str | None = Field(description="Total as printed. Never work it out.")
    photo_damage: str | None = Field(description="Visible damage in the photos, one sentence")


LISTS = ("damage", "lines")
EMPTY = Extraction(**{name: [] if name in LISTS else None for name in Extraction.model_fields})


@dataclass
class Reading:
    """The model's answer, plus what it used, so we can work out the cost."""
    found: Extraction
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class ModelFailed(Exception):
    """The model gave no usable answer. A person takes the claim instead."""


class ModelStep(Protocol):
    """Any provider fits here if it has this one method."""
    def extract(self, given: ModelInput) -> Reading: ...


class PatternModel:
    """No AI: fixed patterns for one layout, and one set of words. Our free baseline."""

    PATTERNS = {
        "repairer": r"(.+)\nREPAIR INVOICE",
        "invoice_number": r"Invoice number: (\S+)",
        "invoice_date": r"Invoice date: (.+)",
        "billed_to": r"Bill to: (.+)",
        "currency": r"Total: ([A-Z]{3})",
        "tax": r"VAT: ([\d.]+)",
        "total": r"Total: [A-Z]{3} ([\d.]+)",
    }
    WORDS = {  # the first word found in the description decides
        "hit my car": "vehicle own_vehicle collision", "pipe": "property building water pipe",
        "storm": "property building storm", "roof": "property building water roof",
        "fire": "property building fire", "theft": "property contents theft",
    }

    def extract(self, given: ModelInput) -> Reading:
        values = {}
        for name, pattern in self.PATTERNS.items():
            match = re.search(pattern, given.text)
            values[name] = match.group(1).strip() if match else None
        if values["invoice_date"]:
            values["invoice_date"] = datetime.strptime(values["invoice_date"], "%d %b %Y").date().isoformat()
        story = re.search(r"What happened: (.+)", given.text).group(1).lower()
        word, path = next(((w, p.split()) for w, p in self.WORDS.items() if w in story), (None, []))
        rows = re.findall(r"Item: (.+) = ([\d.]+)", given.text)
        lines = [ReadLine(description=d, amount=a) for d, a in rows]
        return Reading(Extraction(**values, damage=path, damage_evidence=word, lines=lines, photo_damage=None), "pattern")


class OffModel:
    """The off switch: reads nothing, so every claim goes to a person."""

    def extract(self, given: ModelInput) -> Reading:
        return Reading(EMPTY, "off")


def get_model() -> ModelStep:
    """Pick the provider named in the MODEL_PROVIDER setting."""
    name = os.environ.get("MODEL_PROVIDER", "pattern")
    if name == "pattern":
        return PatternModel()
    if name == "off":
        return OffModel()
    if name == "claude":
        from app.claude_model import ClaudeModel  # imported only when it is used
        return ClaudeModel()
    raise ValueError(f"Unknown MODEL_PROVIDER: {name}")