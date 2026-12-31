"""Ten new stories that nobody looked at while fixing: python -m app.held_out"""
from pathlib import Path

from dotenv import load_dotenv

from app.model import get_model
from app.pipeline import process
from app.reading import read_folder
from app.score import PRICES

# The pack that lends its invoice, a new story, and the right damage path.
# No path means: the story gives no cause, so a person must decide.
STORIES = [
    (1, "The kitchen looks terrible and I had to call someone out on Sunday.", ""),
    (13, "The house was damaged last week. The builder knows the details.", ""),
    (5, "My laptop does not work any more.", ""),
    (14, "The cupboards had to be replaced, see the invoice.", ""),
    (11, "My car needs a new bumper.", ""),
    (1, "There is a wet patch on the wall, and nobody knows where the water comes from.", "property building water unknown"),
    (2, "Last night the gale took half the garden fence down.", "property building storm"),
    (14, "A candle set the curtain alight and the wall is burned.", "property building fire"),
    (5, "When I came home the door was forced and my television was gone.", "property contents theft"),
    (11, "I reversed into a post in the car park.", "vehicle own_vehicle collision"),
]


def main() -> None:
    load_dotenv()
    model, right, slipped, cost = get_model(), 0, 0, 0.0
    for number, story, path in STORIES:
        pack = read_folder(Path(f"packs/claim-{number:03}"))
        pack.form.description = story
        decision = process(pack, model, set())
        found = decision.reading.found
        ready = decision.route == "ready"
        good = ready and found.damage == path.split() if path else not ready
        right += good
        slipped += ready and not good
        price_in, price_out = PRICES.get(decision.reading.model, (0, 0))
        cost += (decision.reading.input_tokens * price_in + decision.reading.output_tokens * price_out) / 1e6
        print(f"{'right' if good else 'WRONG'}  {decision.route:6}  {story}")
        print(f"       {' > '.join(found.damage) or 'no path'}  |  quote: {found.damage_evidence}  |  {', '.join(decision.reasons)}")
    print(f"{right} of {len(STORIES)} right, {slipped} let through (must be 0), ${cost:.4f}")


if __name__ == "__main__":
    main()