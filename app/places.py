"""Find where each value stands on the invoice, and how sure the reader was."""
from datetime import date

# Fields that must be printed on the invoice. "damage" isn't here, because the model chooses it.
PRINTED = ["repairer", "invoice_number", "invoice_date", "billed_to", "tax", "total"]


def ways_to_print(name: str, value: str) -> list[str]:
    """2026-10-02 may be printed as 02 Oct 2026, and 1106.19 as 1.106,19."""
    ways = [value]
    try:
        if name == "invoice_date":
            day = date.fromisoformat(value)
            ways += [day.strftime(f) for f in ("%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%m/%d/%Y")]
        if name in ("tax", "total"):
            grouped = f"{float(value):,.2f}"  # 1,106.19
            ways += [grouped, grouped.translate(str.maketrans(",.", ".,")), value.replace(".", ",")]
    except ValueError:
        pass  # not a real date or number; the claim format will refuse it
    return [way.casefold() for way in ways]


def find_places(found: dict, lines: list[dict]) -> dict:
    """For each field, the first line that holds its value. None if no line does."""
    places = {}
    for name in PRINTED:
        if found.get(name) is None:
            continue
        ways = ways_to_print(name, found[name])
        places[name] = next(
            (line for line in lines if any(way in line["text"].casefold() for way in ways)), None)
    return places


def place_problems(places: dict) -> list[str]:
    """A value that is printed nowhere was made up or misread."""
    return [f"not_on_page_{name}" for name, line in places.items() if line is None]


def lowest_confidence(places: dict, lines: list[dict]) -> float:
    """The weakest line that we used. If no value was found, every line counts."""
    used = [line["confidence"] for line in places.values() if line]
    return min(used or [line["confidence"] for line in lines] or [0.0])