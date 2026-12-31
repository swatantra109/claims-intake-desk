"""Read a claim pack from disk: the submitted form, the invoice and the photos."""
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from app.schema import ClaimForm


@dataclass
class Pack:
    """Everything we have for one claim. The model never gets this."""
    form: ClaimForm
    invoice_text: str
    confidence: float = 100.0
    photos: list[bytes] = field(default_factory=list)


def text_layer(pdf: bytes) -> str:
    """The typed text stored inside a PDF. A scanned picture has none."""
    pages = PdfReader(BytesIO(pdf)).pages
    return "\n".join(page.extract_text() for page in pages)


def read_folder(folder: Path) -> Pack:
    """Read one pack from the Mac. On AWS, DynamoDB, S3 and Textract take over this job."""
    text = text_layer((folder / "invoice.pdf").read_bytes())
    return Pack(
        form=ClaimForm.model_validate_json((folder / "form.json").read_text()),
        invoice_text=text,
        confidence=100.0 if text.strip() else 0.0,
        photos=[path.read_bytes() for path in sorted(folder.glob("photo-*.jpg"))],
    )