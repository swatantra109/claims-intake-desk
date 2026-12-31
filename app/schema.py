"""The shape of a claim. Nothing in this file decides whether a claim is good."""
from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, Field, field_validator

from app.damage import is_complete

class Line(BaseModel):
    """One row of the repair invoice."""
    description: str
    amount: Decimal = Field(ge=0)

class Person(BaseModel):
    """Anyone named in a claim, such as a third party."""
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    address: str | None = None
    email: str | None = None

    @property
    def name(self) -> str:
        """First and last name together."""
        return f"{self.first_name} {self.last_name}"


class Policyholder(Person):
    """The person who makes the claim. We must be able to reach them."""
    address: str = Field(min_length=1)
    email: str = Field(min_length=1)


class ClaimForm(BaseModel):
    """What the customer submits. The form fills this in, never the model."""
    claim_id: str
    policyholder: Policyholder
    policy_number: str = Field(min_length=1)
    third_parties: list[Person] = Field(max_length=4)
    claim_date: date
    loss_at: datetime
    place: str
    people_injured: int = Field(ge=0)
    description: str = Field(min_length=1)


class Claim(ClaimForm):
    """The submitted form, plus what was read from the documents."""
    # Suggested by the model, checked against our tree
    damage: list[str]
    # Copied from the repair invoice
    repairer: str
    invoice_number: str
    invoice_date: date
    billed_to: str
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    lines: list[Line] = Field(min_length=1)
    tax: Decimal = Field(ge=0)
    total: Decimal = Field(ge=0)

    @field_validator("damage")
    @classmethod
    def damage_must_be_a_full_path(cls, path: list[str]) -> list[str]:
        """Refuse a path that our tree doesn't allow, or that stops too early."""
        if not is_complete(path):
            raise ValueError("not a full path in the damage tree")
        return path