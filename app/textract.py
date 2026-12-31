"""Read a one-page PDF in S3 with Amazon Textract."""
import re

import boto3

textract = boto3.client("textract")


def to_lines(blocks: list[dict]) -> list[dict]:
    """Keep only whole lines: the text, the confidence and the box on the page."""
    lines = []
    for block in blocks:
        if block["BlockType"] != "LINE":
            continue
        box = block["Geometry"]["BoundingBox"]
        lines.append({
            "text": block["Text"],
            "confidence": round(block["Confidence"], 1),
            "box": [round(box[k], 4) for k in ("Left", "Top", "Width", "Height")],
        })
    return lines


def to_amount(text: str) -> str | None:
    """1,106.19 and 1.106,19 and € 1 106,19 all become 1106.19."""
    number = re.search(r"\d[\d.,\s]*[.,]\d\d\b", text)
    if number is None:
        return None
    digits = re.sub(r"\D", "", number.group())
    return f"{digits[:-2]}.{digits[-2:]}"


def read_invoice(bucket: str, key: str) -> tuple[list[dict], str | None]:
    """The lines, plus the total as Textract itself understood it."""
    reply = textract.analyze_expense(Document={"S3Object": {"Bucket": bucket, "Name": key}})
    lines, total = [], None
    for document in reply["ExpenseDocuments"]:
        lines += to_lines(document.get("Blocks", []))
        for item in document["SummaryFields"]:
            if item["Type"]["Text"] == "TOTAL":
                total = to_amount(item["ValueDetection"]["Text"])
    return lines, total