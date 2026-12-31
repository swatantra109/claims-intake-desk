"""Compare results with the answer keys: python -m app.score [out/results.json]"""
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

# US dollars for one million tokens: (input, output). Check them before you quote them.
PRICES = {"claude-opus-5-6": (4.00, 20.00), "claude-sonnet-5-6": (2.00, 10.00),
          "claude-haiku-5-5": (0.10, 0.50)}  # Haiku: for prompts up to 100,000 tokens

def same(found, true) -> bool:
    """1106.2 equals 1106.20, and ASHA equals Asha. Anything else must match."""
    if isinstance(true, dict):  # compare part by part
        return isinstance(found, dict) and all(same(found.get(k), v) for k, v in true.items())
    if isinstance(true, list):  # the same length, and the same in every place
        return len(found or []) == len(true) and all(same(f, t) for f, t in zip(found, true))
    try:
        return Decimal(found) == Decimal(true)
    except (InvalidOperation, TypeError, ValueError):
        return str(found).casefold().split() == str(true).casefold().split()


def score(results: dict, answers: Path = Path("answers")) -> dict:
    """The numbers that matter, worked out from every pack that was run."""
    right = fields = straight = slipped = good = reason_found = bad = 0
    cost, wrong = 0.0, []
    for name, result in results.items():
        answer = json.loads((answers / f"{name}.json").read_text())
        true = {k: answer["claim"][k] for k in result["found"] if k in answer["claim"]}  # what was read
        misses = [k for k, v in true.items() if not same(result["found"].get(k), v)]
        fields += len(true)
        right += len(true) - len(misses)
        ready = result["route"] == "ready"
        if answer["route"] == "ready":
            good += 1
            straight += ready
        else:
            bad += 1
            reason_found += answer["reason"] in result["reasons"]
        if ready and (misses or answer["route"] == "review"):
            slipped += 1  # the one number that must stay at zero
        if misses:
            wrong.append(f"{name}: {', '.join(misses)}")
        price_in, price_out = PRICES.get(result["model"], (0, 0))
        cost += (result["input_tokens"] * price_in + result["output_tokens"] * price_out) / 1e6
    return {"packs": len(results), "field_accuracy": right / fields,
            "good": good, "straight_through": straight, "bad": bad,
            "bad_with_right_reason": reason_found, "slipped_through": slipped,
            "cost": cost, "wrong": wrong}


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "out/results.json")
    s = score(json.loads(path.read_text()))
    print(f"Packs scored             {s['packs']}")
    print(f"Fields read correctly    {s['field_accuracy']:.1%}")
    print(f"Good claims, no person   {s['straight_through']} of {s['good']}")
    print(f"Bad claims, right reason {s['bad_with_right_reason']} of {s['bad']}")
    print(f"Wrong claims let through {s['slipped_through']}  (must be 0)")
    print(f"Model cost               ${s['cost']:.4f}")
    for line in s["wrong"]:
        print("  misread", line)


if __name__ == "__main__":
    main()