"""Join the results that came from AWS, score them, and try other confidence limits.

python -m app.collect run1
"""
import json
import sys
from pathlib import Path

from app.score import score


def load_run(run: str, folder: Path = Path("out/work")) -> dict:
    """run1-claim-001/result.json becomes the result of claim-001."""
    results = {}
    for path in sorted(folder.glob(f"{run}-claim-*/result.json")):
        results[path.parent.name.removeprefix(f"{run}-")] = json.loads(path.read_text())
    return results


def with_limit(results: dict, limit: float) -> dict:
    """The same results, as if MIN_CONFIDENCE had been this number."""
    changed = {}
    for name, r in results.items():
        reasons = [x for x in r["reasons"] if x != "hard_to_read"]
        if r["confidence"] < limit:
            reasons.append("hard_to_read")
        changed[name] = {**r, "reasons": reasons, "route": "review" if reasons else "ready"}
    return changed


def main() -> None:
    results = load_run(sys.argv[1])
    if not results:
        sys.exit("No results found. Are the runs finished, and is the run's name right?")
    Path("out/aws.json").write_text(json.dumps(results, indent=2))
    print(f"{len(results)} results saved to out/aws.json")
    print("limit  no person  let through")
    for limit in (50, 70, 80, 90, 95, 98, 99.5):
        s = score(with_limit(results, limit))
        print(f"{limit:5}  {s['straight_through']:2} of {s['good']}   {s['slipped_through']}")


if __name__ == "__main__":
    main()