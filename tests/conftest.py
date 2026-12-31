"""A pretend AWS for the tests. Nothing here leaves your Mac."""
import os
import re
from io import BytesIO
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from app.reading import text_layer

# Set before app.store is imported, because it reads them on import.
os.environ.update(AWS_DEFAULT_REGION="us-east-1", AWS_ACCESS_KEY_ID="test",
                  AWS_SECRET_ACCESS_KEY="test", BUCKET="claims-test", TABLE="claims-test")


def fake_blocks(pdf: bytes) -> list[dict]:
    """Lines the way Textract returns them. It can't see white text on white."""
    lines = [t for t in text_layer(pdf).splitlines() if "Note to reader" not in t]
    sure = 99.0 if lines else 41.0  # a page with no typed text is the blurred scan
    return [{"BlockType": "LINE", "Text": text, "Confidence": sure,
             "Geometry": {"BoundingBox": {"Left": 0.1, "Top": 0.05 + 0.03 * i, "Width": 0.5, "Height": 0.02}}}
            for i, text in enumerate(lines or ["lnv0ice", "T0tal"])]


class FakeTextract:
    """Reads the PDF from the pretend S3 and answers in Textract's format."""

    def _pdf(self, request) -> bytes:
        place = request["S3Object"]
        return boto3.client("s3").get_object(Bucket=place["Bucket"], Key=place["Name"])["Body"].read()

    def analyze_expense(self, Document):
        blocks = fake_blocks(self._pdf(Document))
        totals = [b["Text"] for b in blocks if b["Text"].startswith(("Total", "Amount due"))]
        fields = [{"Type": {"Text": "TOTAL"}, "ValueDetection": {"Text": t}} for t in totals]
        return {"ExpenseDocuments": [{"Blocks": blocks, "SummaryFields": fields}]}


class FakeComprehend:
    """Finds the customer's name on the invoice and nothing else."""

    def detect_pii_entities(self, Text, LanguageCode):
        names = re.finditer(r"(?:Bill to:|customer) ([A-Z]\w+ [A-Z]\w+)", Text)
        return {"Entities": [{"Type": "NAME", "BeginOffset": n.start(1), "EndOffset": n.end(1)} for n in names]}


@pytest.fixture
def aws(monkeypatch):
    """An empty bucket and table, and readers that need no account."""
    with mock_aws(config={"stepfunctions": {"execute_state_machine": True}}):
        from app import privacy, store, submit, textract
        boto3.client("s3").create_bucket(Bucket="claims-test")
        table = boto3.resource("dynamodb").create_table(
            TableName="claims-test", BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}])
        monkeypatch.setattr(store, "s3", boto3.client("s3"))
        monkeypatch.setattr(store, "table", table)
        monkeypatch.setattr(textract, "textract", FakeTextract())
        monkeypatch.setattr(privacy, "comprehend", FakeComprehend())
        monkeypatch.setenv("MODEL_PROVIDER", "pattern")
        yield store


@pytest.fixture
def sent(aws, monkeypatch) -> list[dict]:
    """Collects the events that would go to EventBridge."""
    from app import submit
    events = []

    class FakeEvents:
        def put_events(self, Entries):
            events.extend(Entries)
            return {"FailedEntryCount": 0}
    monkeypatch.setattr(submit, "events", FakeEvents())
    return events


@pytest.fixture
def upload(aws, sent):
    """Submit a sample pack, as the customer's form would."""
    from app import submit

    def go(n: int) -> str:
        submit.submit_pack(Path(f"packs/claim-{n:03}"), f"claim-{n:03}")
        return f"claim-{n:03}"
    return go