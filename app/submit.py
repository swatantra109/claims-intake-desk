"""Submit a claim the way the customer's form does: details, files, then one event.

python -m app.submit claim-001        one sample pack
python -m app.submit all run1         all 30, as run1-claim-001 and so on
"""
import json
import os
import sys
from pathlib import Path

import boto3

from app import store
from app.schema import ClaimForm

events = boto3.client("events")


def send_event(claim_id: str) -> None:
    """Tell everyone who listens that a claim was submitted. Only its number goes along."""
    reply = events.put_events(Entries=[{
        "Source": os.environ.get("EVENT_SOURCE", "claims.form"),
        "DetailType": "ClaimSubmitted",
        "Detail": json.dumps({"claim_id": claim_id})}])
    if reply["FailedEntryCount"]:  # this call reports trouble without raising an error
        raise RuntimeError(f"event not sent: {reply['Entries'][0].get('ErrorCode')}")


def submit_pack(folder: Path, claim_id: str) -> None:
    """The event goes last, so everything is in place when the workflow starts."""
    details = json.loads((folder / "form.json").read_text())
    store.save_form(ClaimForm(**{**details, "claim_id": claim_id}))
    for path in [folder / "invoice.pdf", *sorted(folder.glob("photo-*.jpg"))]:
        store.s3.upload_file(str(path), store.BUCKET, f"uploads/{claim_id}/{path.name}")
    store.set_status(claim_id, "submitted")
    send_event(claim_id)
    print(f"submitted {claim_id}")


def main() -> None:
    name, run = (sys.argv + [""])[1:3]
    folders = sorted(Path("packs").glob("claim-*")) if name == "all" else [Path("packs") / name]
    for folder in folders:
        submit_pack(folder, f"{run}-{folder.name}" if run else folder.name)


if __name__ == "__main__":
    main()