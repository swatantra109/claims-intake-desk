"""The business rules. Plain code decides; the model never approves a claim."""
from app.schema import Claim

HOME_CURRENCY = "USD"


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