"""S3 holds the files. DynamoDB holds the submitted form and the status of each claim."""
import json
import os
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from pydantic import ValidationError

from app.schema import ClaimForm

s3 = boto3.client("s3", config=Config(signature_version="s3v4"))
table = boto3.resource("dynamodb").Table(os.environ["TABLE"])
BUCKET = os.environ["BUCKET"]


def save_form(form: ClaimForm) -> None:
    """The submitted details, apart from the status, so a list of claims never shows them."""
    table.put_item(Item={"pk": f"form#{form.claim_id}", "form": form.model_dump(mode="json"),
                         "expires": int(time.time()) + 30 * 86400})  # DynamoDB deletes it after 30 days


def get_form(claim_id: str) -> ClaimForm:
    saved = table.get_item(Key={"pk": f"form#{claim_id}"})["Item"]["form"]
    try:
        return ClaimForm(**saved)
    except ValidationError:  # its text quotes the values, and errors end up in logs and traces
        raise ValueError("the saved form doesn't fit the claim format") from None


def save(claim_id: str, name: str, data: dict) -> None:
    """Write one step's result, such as work/claim-001/read.json."""
    s3.put_object(Bucket=BUCKET, Key=f"work/{claim_id}/{name}.json",
                  Body=json.dumps(data), ContentType="application/json")


def load(claim_id: str, name: str) -> dict:
    """Read a step's result back. An empty dict means the step left nothing."""
    try:
        reply = s3.get_object(Bucket=BUCKET, Key=f"work/{claim_id}/{name}.json")
    except s3.exceptions.NoSuchKey:
        return {}
    return json.loads(reply["Body"].read())


def get_file(claim_id: str, name: str) -> bytes:
    return s3.get_object(Bucket=BUCKET, Key=f"uploads/{claim_id}/{name}")["Body"].read()


def has_file(claim_id: str, name: str) -> bool:
    reply = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"uploads/{claim_id}/{name}")
    return reply["KeyCount"] > 0


def photo_names(claim_id: str) -> list[str]:
    reply = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"uploads/{claim_id}/photo-")
    return [item["Key"].split("/")[-1] for item in reply.get("Contents", [])]


def first_time(invoice_key: str, claim_id: str) -> bool:
    """Write the invoice down once. False means another claim already has it."""
    try:
        table.put_item(
            Item={"pk": f"invoice#{invoice_key}", "claim_id": claim_id},
            ConditionExpression="attribute_not_exists(pk) OR claim_id = :me",
            ExpressionAttributeValues={":me": claim_id},
        )
        return True
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def set_status(claim_id: str, status: str, **more) -> None:
    """Change the claim's status and any other named values."""
    values = {"status": status, "updated": int(time.time()), **more}
    table.update_item(
        Key={"pk": f"claim#{claim_id}"},
        UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in values),
        ExpressionAttributeNames={f"#{k}": k for k in values},
        ExpressionAttributeValues={f":{k}": v for k, v in values.items()},
    )


def get_status(claim_id: str) -> dict:
    return table.get_item(Key={"pk": f"claim#{claim_id}"}).get("Item", {})