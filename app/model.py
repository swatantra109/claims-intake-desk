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