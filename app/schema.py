"""The shape of a claim. Nothing in this file decides whether a claim is good."""
from decimal import Decimal
from pydantic import BaseModel, Field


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