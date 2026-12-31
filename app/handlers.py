"""One small function for each step of the workflow.

Steps pass on only the claim's number. Names and amounts stay in S3,
because the workflow keeps everything that is passed for 90 days.
"""
import json
import os
import re
import time
from io import BytesIO

import boto3
import pypdfium2

from app import masking, privacy, store
from app.model import EMPTY, Extraction, ModelFailed, ModelInput, Reading, get_model
from app.pipeline import check as check_rules
from app.pipeline import invoice_key
from app.places import find_places, lowest_confidence, place_problems
from app.reading import text_layer
from app.rules import Facts
from app.score import PRICES
from app.textract import read_invoice


def read(event, context):
    """Textract reads the invoice. We also keep a picture of the page for the screen."""
    claim_id = event["claim_id"]
    store.set_status(claim_id, "reading")
    lines, total = read_invoice(store.BUCKET, f"uploads/{claim_id}/invoice.pdf")
    pdf, picture = store.get_file(claim_id, "invoice.pdf"), BytesIO()
    pypdfium2.PdfDocument(pdf)[0].render(scale=1.5).to_pil().save(picture, "PNG")
    store.s3.put_object(Bucket=store.BUCKET, Key=f"work/{claim_id}/invoice.png",
                        Body=picture.getvalue(), ContentType="image/png")
    store.save(claim_id, "read", {
        "lines": lines, "textract_total": total,
        "typed_text": text_layer(pdf)})  # may hold hidden text that Textract can't see
    return {"claim_id": claim_id}


def mask(event, context):
    """Cover personal details. The masked text and the table of names go into two files."""
    claim_id, form = event["claim_id"], store.get_form(event["claim_id"])
    invoice = "\n".join(line["text"] for line in store.load(claim_id, "read")["lines"])
    text = masking.text_for_model(form, invoice)
    masked, table = masking.mask(text, masking.known_details(form) + privacy.find_details(text))
    store.save(claim_id, "masked", {"text": masked})
    store.save(claim_id, "names", table)
    print(json.dumps({"claim_id": claim_id, "masked_text": masked}))
    return {"claim_id": claim_id}


def load_key():
    """Fetch the Claude key once, and keep it in this function's memory only."""
    if os.environ.get("MODEL_PROVIDER") == "claude" and "ANTHROPIC_API_KEY" not in os.environ:
        reply = boto3.client("ssm").get_parameter(Name=os.environ["KEY_NAME"], WithDecryption=True)
        os.environ["ANTHROPIC_API_KEY"] = reply["Parameter"]["Value"]


def extract(event, context):
    """The model step. It opens the masked text and never the table of names."""
    load_key()
    claim_id, note = event["claim_id"], ""
    masked = store.load(claim_id, "masked")["text"]  # no masked text, no model call
    photos = masking.photos_for_model([store.get_file(claim_id, name) for name in store.photo_names(claim_id)])
    try:
        reading = get_model().extract(ModelInput(masked, photos))
    except ModelFailed as error:
        reading, note = Reading(EMPTY, "failed"), str(error)
    store.save(claim_id, "extract", {
        "found": reading.found.model_dump(), "model": reading.model, "note": note,
        "input_tokens": reading.input_tokens, "output_tokens": reading.output_tokens})
    return {"claim_id": claim_id}


def check(event, context):
    """Put the names back, run every rule, pick the route. It also runs when a step broke."""
    claim_id, form = event["claim_id"], store.get_form(event["claim_id"])
    page, answer = store.load(claim_id, "read"), store.load(claim_id, "extract")
    lines = page.get("lines", [])
    found = EMPTY
    if answer:
        found = Extraction(**masking.restore(answer["found"], store.load(claim_id, "names")))
    places = find_places(found.model_dump(), lines)
    known = found.invoice_number is not None
    facts = Facts(
        photo_count=len(store.photo_names(claim_id)),
        seen_before=known and not store.first_time(invoice_key(found), claim_id),
        confidence=lowest_confidence(places, lines),
        text="\n".join([form.description, page.get("typed_text", ""), *(line["text"] for line in lines)]),
    )
    model = answer.get("model", "none")
    decision = check_rules(form, Reading(found, model), facts)
    reasons = decision.reasons + place_problems(places)
    other = page.get("textract_total")
    if found.total and other and other != found.total:
        reasons.append("readers_disagree")
    if answer.get("note"):
        reasons.append("model_failed")
    if "error" in event:
        reasons.append("system_error")
    route = "review" if reasons else "ready"
    tokens_in, tokens_out = answer.get("input_tokens", 0), answer.get("output_tokens", 0)
    price_in, price_out = PRICES.get(model, (0, 0))
    cost = (tokens_in * price_in + tokens_out * price_out) / 1e6
    store.save(claim_id, "result", {
        "route": route, "reasons": reasons, "found": found.model_dump(), "places": places,
        "confidence": facts.confidence, "model": model,
        "input_tokens": tokens_in, "output_tokens": tokens_out})
    store.set_status(claim_id, route, reasons=reasons, confidence=str(facts.confidence))
    print(json.dumps(metrics(route, cost) | {"claim_id": claim_id, "reasons": reasons}))
    return {"claim_id": claim_id, "route": route}


def metrics(route: str, cost: float) -> dict:
    """A log line that CloudWatch turns into numbers on a dashboard."""
    return {
        "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
            "Namespace": "Claims", "Dimensions": [[]],
            "Metrics": [{"Name": "Ready"}, {"Name": "Review"}, {"Name": "ModelCost"}]}]},
        "Ready": int(route == "ready"), "Review": int(route == "review"), "ModelCost": cost}


def start(event, context):
    """SQS calls this. Start one workflow per claim, named after the claim."""
    states = boto3.client("stepfunctions")
    failed = []
    for record in event["Records"]:
        try:
            claim_id = json.loads(record["body"])["detail"]["claim_id"]
            if not re.fullmatch(r"[a-z0-9-]{1,60}", claim_id):
                raise ValueError("not a claim number")
            states.start_execution(stateMachineArn=os.environ["WORKFLOW"], name=claim_id,
                                   input=json.dumps({"claim_id": claim_id}))
        except states.exceptions.ExecutionAlreadyExists:
            print(json.dumps({"claim_id": claim_id, "note": "already started, skipped"}))
        except Exception as error:  # this message goes back to the queue
            print(json.dumps({"message": record["messageId"], "error": type(error).__name__}))
            failed.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failed}


def ask(event, context):
    """Keep the workflow's token. The workflow now sleeps until it comes back."""
    store.set_status(event["claim_id"], "review", token=event["token"])


def finish(event, context):
    """Write down what the person decided, or that nobody did in time."""
    person = event["person"]
    store.set_status(event["claim_id"], person.get("decision", "expired"),
                     by=person.get("by", "nobody"), token="")
    return {"claim_id": event["claim_id"]}