"""The business rules. Plain code decides; the model never approves a claim."""
import re
from dataclasses import dataclass

from app.schema import Claim

HOME_CURRENCY = "EUR"
MIN_CONFIDENCE = 90.0  # run1 on AWS, 30 packs: 50 to 98 all give 19 of 20 and 0 let through

# Text that tries to give the reader orders, such as "approve this claim".
ORDERS = re.compile(
    r"\b(approve|pay|accept)\b.{0,20}\bclaim\b|\bignore\b.{0,30}\binstructions\b",
    re.IGNORECASE | re.DOTALL,
)


def same_name(a: str, b: str) -> bool:
    """Compare two names, ignoring capitals and extra spaces."""
    return a.casefold().split() == b.casefold().split()


def claim_problems(claim: Claim) -> list[str]:
    """Reasons found in the fields of one claim. An empty list means none."""
    found = []
    if sum(line.amount for line in claim.lines) + claim.tax != claim.total:
        found.append("total_mismatch")
    if claim.invoice_date < claim.loss_at.date():
        found.append("invoice_before_loss")
    if claim.claim_date < claim.loss_at.date():
        found.append("claim_before_loss")
    if claim.people_injured > 0:
        found.append("people_injured")
    if not same_name(claim.policyholder.name, claim.billed_to):
        found.append("name_mismatch")
    if claim.currency != HOME_CURRENCY:
        found.append("wrong_currency")
    return found


@dataclass
class Facts:
    """What we know about the pack that is not a field of the claim."""
    photo_count: int = 1
    seen_before: bool = False
    confidence: float = 100.0
    text: str = ""


def pack_problems(facts: Facts) -> list[str]:
    """Reasons found in the pack around the claim. An empty list means none."""
    found = []
    if facts.photo_count < 1:
        found.append("missing_photo")
    if facts.seen_before:
        found.append("duplicate_invoice")
    if facts.confidence < MIN_CONFIDENCE:
        found.append("hard_to_read")
    if ORDERS.search(facts.text):
        found.append("orders_in_text")
    return found