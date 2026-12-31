"""Cover personal details before the model sees the text, and put them back afterwards."""
import os
import re

from app.schema import ClaimForm

TOKEN = re.compile(r"\b(?:PERSON|EMAIL|ADDRESS|PHONE|POLICY|NUMBER)_\d+\b")

# A small stand-in for Amazon Comprehend, for the Mac. It only knows these three shapes.
SHAPES = [
    ("EMAIL", r"\S+@\S+\.\w+"),
    ("PHONE", r"\+\d[\d ()-]{7,}\d"),
    ("PERSON", r"(?:Bill to:|customer) ([A-Z]\w+ [A-Z]\w+)"),
]


def text_for_model(form: ClaimForm, invoice_text: str) -> str:
    """All that the model needs. The rest of the form stays with us."""
    return f"What happened: {form.description}\n--- repair invoice ---\n{invoice_text}"


def known_details(form: ClaimForm) -> list[tuple[str, str]]:
    """What the customer told us about people. We know these, so nobody has to find them."""
    details = [("POLICY", form.policy_number)]
    for person in [form.policyholder, *form.third_parties]:
        details += [("PERSON", person.name), ("ADDRESS", person.address or ""), ("EMAIL", person.email or "")]
    return details


def find_by_shape(text: str) -> list[tuple[str, str]]:
    """Details that are not on the form, such as another name on the invoice."""
    return [(kind, value) for kind, shape in SHAPES for value in re.findall(shape, text)]


def mask(text: str, details: list[tuple[str, str]]) -> tuple[str, dict]:
    """Replace every detail by a placeholder. The table says which is which."""
    text = TOKEN.sub("[removed]", text)  # a document may not bring its own placeholders
    table = {}
    for kind, value in details:
        value = value.strip(" .,:;")
        if len(value) > 1 and value.casefold() not in [known.casefold() for known in table.values()]:
            number = 1 + sum(token.startswith(kind) for token in table)
            table[f"{kind}_{number}"] = value
    for token, value in sorted(table.items(), key=lambda pair: len(pair[1]), reverse=True):
        words = r"\s+".join(re.escape(word) for word in value.split())
        text = re.sub(rf"(?<!\w){words}(?!\w)", token, text, flags=re.IGNORECASE)
    return text, table


def restore(value, table: dict):
    """Put the real details back into an answer, however deep they sit in it."""
    if isinstance(value, str):
        return TOKEN.sub(lambda match: table.get(match.group(), match.group()), value)
    if isinstance(value, list):
        return [restore(item, table) for item in value]
    if isinstance(value, dict):
        return {name: restore(item, table) for name, item in value.items()}
    return value


def photos_for_model(photos: list[bytes]) -> list[bytes]:
    """Masking works on text, so a photo stays here unless you allow it."""
    return photos if os.environ.get("SEND_PHOTOS") == "yes" else []