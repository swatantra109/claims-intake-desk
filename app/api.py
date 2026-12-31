"""The API behind the review screen. API Gateway checks the sign-in first."""
import json
import os
import re
import uuid
from pathlib import Path

import boto3
from pydantic import ValidationError

from app import store, submit
from app.damage import TREE
from app.model import Extraction
from app.pipeline import build_claim
from app.schema import ClaimForm

states = boto3.client("stepfunctions")
UPLOADS = {"invoice.pdf": "application/pdf", "photo-1.jpg": "image/jpeg"}


def answer(code: int, body: dict) -> dict:
    return {"statusCode": code, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, default=str)}


def link(action: str, key: str, **more) -> str:
    """A web address that allows one action on one file, for 15 minutes."""
    return store.s3.generate_presigned_url(
        action, Params={"Bucket": store.BUCKET, "Key": key, **more}, ExpiresIn=900)


def page() -> dict:
    """The review screen itself. It holds no data, so it needs no sign-in."""
    html = Path("web/index.html").read_text()
    html = html.replace("__CLIENT_ID__", os.environ["CLIENT_ID"]).replace("__LOGIN__", os.environ["LOGIN"])
    return {"statusCode": 200, "headers": {"content-type": "text/html; charset=utf-8"}, "body": html}


def list_claims() -> dict:
    """Every claim with its status and reasons. No names and no amounts."""
    items, more = [], {}
    while True:
        reply = store.table.scan(**more)
        items += [i for i in reply["Items"] if i["pk"].startswith("claim#")]
        if "LastEvaluatedKey" not in reply:
            break
        more = {"ExclusiveStartKey": reply["LastEvaluatedKey"]}
    items.sort(key=lambda i: i.get("updated", 0), reverse=True)
    return answer(200, {"claims": [
        {"id": i["pk"].split("#")[1], "status": i["status"], "reasons": i.get("reasons", []),
         "by": i.get("by", "")} for i in items]})


def wrong_fields(error: ValidationError) -> list[str]:
    return sorted({f"check_{e['loc'][0]}" for e in error.errors()})


def new_claim(details: dict) -> dict:
    """Save the form under a new number, and hand out one upload link for each file."""
    claim_id = f"claim-{uuid.uuid4().hex[:10]}"
    try:
        store.save_form(ClaimForm(**{**details, "claim_id": claim_id}))
    except ValidationError as error:
        return answer(400, {"error": "Please fix these fields first.", "fields": wrong_fields(error)})
    store.set_status(claim_id, "new")
    links = {name: link("put_object", f"uploads/{claim_id}/{name}", ContentType=kind)
             for name, kind in UPLOADS.items()}
    return answer(200, {"id": claim_id, "uploads": links, "types": UPLOADS})


def submit_claim(claim_id: str) -> dict:
    """The files are there, so send the event that starts the workflow."""
    if store.get_status(claim_id).get("status") != "new":
        return answer(409, {"error": "This claim was already submitted."})
    if not store.has_file(claim_id, "invoice.pdf"):
        return answer(400, {"error": "The invoice is missing."})
    store.set_status(claim_id, "submitted")
    try:
        submit.send_event(claim_id)
    except Exception:
        store.set_status(claim_id, "new")  # so the customer can press Submit again
        raise
    return answer(200, {"id": claim_id})


def one_claim(claim_id: str) -> dict:
    """The form, what was read, the damage tree, and links to the pictures."""
    item, result = store.get_status(claim_id), store.load(claim_id, "result")
    if not item:
        return answer(404, {"error": "No such claim."})
    photos = [link("get_object", f"uploads/{claim_id}/{name}") for name in store.photo_names(claim_id)]
    return answer(200, {"id": claim_id, "status": item["status"], "reasons": item.get("reasons", []),
                        "form": store.get_form(claim_id).model_dump(mode="json"),
                        "found": result.get("found", {}), "places": result.get("places", {}),
                        "picture": link("get_object", f"work/{claim_id}/invoice.png"),
                        "photos": photos, "tree": TREE})


def decide(claim_id: str, body: dict, who: str) -> dict:
    """A person approves or returns the claim. This is the only way to approve."""
    decision, item = body.get("decision"), store.get_status(claim_id)
    if decision not in ("approved", "returned"):
        return answer(400, {"error": "The decision must be approved or returned."})
    if item.get("status") not in ("ready", "review"):
        return answer(409, {"error": "This claim is not waiting for a decision."})
    if item["status"] == "review" and not item.get("token"):  # the workflow needs a second more
        return answer(409, {"error": "This claim is almost ready. Try again in a few seconds."})
    if decision == "approved":
        try:
            fields = Extraction(**body["fields"])
            claim, missing = build_claim(store.get_form(claim_id), fields)
        except ValidationError as error:  # for example "two" where a number belongs
            claim, missing = None, wrong_fields(error)
        if claim is None:
            return answer(400, {"error": "Please fix these fields first.", "fields": missing})
        if fields.model_dump() != store.load(claim_id, "result").get("found"):
            save_correction(claim_id, claim, item)
    if item["status"] == "ready":
        store.set_status(claim_id, decision, by=who)
        return answer(200, {"status": decision})
    try:
        states.send_task_success(taskToken=item["token"],
                                 output=json.dumps({"decision": decision, "by": who}))
    except (states.exceptions.InvalidToken, states.exceptions.TaskTimedOut,
            states.exceptions.TaskDoesNotExist):
        return answer(409, {"error": "Someone else has already decided this claim."})
    return answer(200, {"status": decision})


def save_correction(claim_id: str, claim, item: dict) -> None:
    """Every correction becomes a new answer key. It keeps only what the model has to read."""
    reasons = list(item.get("reasons", []))
    read = claim.model_dump(mode="json", include=set(Extraction.model_fields))
    key = {"claim": read, "route": "review" if reasons else "ready",
           "reason": reasons[0] if reasons else None}
    store.s3.put_object(Bucket=store.BUCKET, Key=f"corrections/{claim_id}.json", Body=json.dumps(key))


def handler(event, context):
    """API Gateway calls this for every request and names the route."""
    route = event["routeKey"]
    if route == "GET /":
        return page()
    who = event["requestContext"]["authorizer"]["jwt"]["claims"]["username"]
    claim_id = (event.get("pathParameters") or {}).get("id", "")
    if claim_id and not re.fullmatch(r"[a-z0-9-]{1,60}", claim_id):
        return answer(400, {"error": "That is not a claim number."})
    if route == "GET /claims":
        return list_claims()
    if route == "POST /claims":
        return new_claim(json.loads(event["body"]))
    if route == "GET /claims/{id}":
        return one_claim(claim_id)
    if route == "POST /claims/{id}/submit":
        return submit_claim(claim_id)
    if route == "POST /claims/{id}/decision":
        return decide(claim_id, json.loads(event["body"]), who)
    return answer(404, {"error": "No such page."})