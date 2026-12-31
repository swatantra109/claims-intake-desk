"""Find personal details with Amazon Comprehend. Masking itself happens in app/masking.py."""
import boto3

comprehend = boto3.client("comprehend")

# Comprehend's types, and the placeholder each one gets. Dates and amounts stay readable.
KINDS = {"NAME": "PERSON", "ADDRESS": "ADDRESS", "EMAIL": "EMAIL", "PHONE": "PHONE",
         "BANK_ACCOUNT_NUMBER": "NUMBER", "INTERNATIONAL_BANK_ACCOUNT_NUMBER": "NUMBER",
         "CREDIT_DEBIT_NUMBER": "NUMBER", "DRIVER_ID": "NUMBER", "LICENSE_PLATE": "NUMBER",
         "PASSPORT_NUMBER": "NUMBER", "SSN": "NUMBER"}


def find_details(text: str) -> list[tuple[str, str]]:
    """Every personal detail in the text, with its kind."""
    reply = comprehend.detect_pii_entities(Text=text, LanguageCode="en")
    return [(KINDS[e["Type"]], text[e["BeginOffset"]:e["EndOffset"]])
            for e in reply["Entities"] if e["Type"] in KINDS]