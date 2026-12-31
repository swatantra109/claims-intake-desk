"""The shape of a claim. Nothing in this file decides whether a claim is good."""
from decimal import Decimal
from pydantic import BaseModel, Field


class Line(BaseModel):
    """One row of the repair invoice."""
    description: str
    amount: Decimal = Field(ge=0)