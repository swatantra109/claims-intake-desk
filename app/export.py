"""Write the results as one table: python -m app.export  (one JSON line per claim)"""
import json
from pathlib import Path

results = json.loads(Path("out/aws.json").read_text())
with open("out/claims.jsonl", "w") as table:
    for name, r in results.items():
        found = r["found"]
        try:
            total = float(found["total"])
        except (TypeError, ValueError):
            total = None  # an empty cell, which the quality rules will count
        table.write(json.dumps({
            "claim_id": name, "route": r["route"], "damage": " > ".join(found["damage"]) or None,
            "currency": found["currency"], "invoice_number": found["invoice_number"], "total": total}) + "\n")
print(f"{len(results)} rows saved to out/claims.jsonl")
