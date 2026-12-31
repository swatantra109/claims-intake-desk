"""Run claim packs on the Mac.

python -m app.run_local                  all packs
python -m app.run_local claim-001        one pack
"""
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.model import get_model
from app.pipeline import process
from app.reading import read_folder


def main() -> None:
    load_dotenv()  # copies the settings in .env into this program's environment
    names = sys.argv[1:] or [p.name for p in sorted(Path("packs").glob("claim-*"))]
    model, seen, results = get_model(), set(), {}
    for name in names:
        pack = read_folder(Path("packs") / name)
        decision = process(pack, model, seen)
        results[name] = {
            "route": decision.route,
            "reasons": decision.reasons,
            "found": decision.reading.found.model_dump(),
            "model": decision.reading.model,
            "input_tokens": decision.reading.input_tokens,
            "output_tokens": decision.reading.output_tokens,
        }
        print(f"{name}  {decision.route:7} {', '.join(decision.reasons)}")
    Path("out").mkdir(exist_ok=True)
    Path("out/results.json").write_text(json.dumps(results, indent=2) + "\n")
    ready = sum(r["route"] == "ready" for r in results.values())
    print(f"{ready} ready, {len(results) - ready} for a person. Saved to out/results.json")


if __name__ == "__main__":
    main()