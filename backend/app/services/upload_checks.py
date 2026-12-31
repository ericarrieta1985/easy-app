"""Size, format and page-count checks that run before any AI call."""

from __future__ import annotations

from io import BytesIO

from fastapi import HTTPException, UploadFile
from pypdf import PdfReader

from app.config import settings


def max_upload_bytes() -> int:
    return settings.max_upload_mb * 1024 * 1024


async def read_pdf(upload: UploadFile, label: str) -> bytes:
    if upload.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail=f"The {label} must be a PDF file.")

    limit = max_upload_bytes()
    pdf_bytes = await upload.read(limit + 1)
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail=f"The {label} PDF is empty.")
    if len(pdf_bytes) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"The {label} is larger than {settings.max_upload_mb} MB.",
        )

    # The PDF specification allows some leading bytes before the header.
    if b"%PDF-" not in pdf_bytes[:1024]:
        raise HTTPException(status_code=400, detail=f"The {label} is not a real PDF file.")

    try:
        reader = PdfReader(BytesIO(pdf_bytes))
        # Many official forms are encrypted with an empty password.
        if reader.is_encrypted and not reader.decrypt(""):
            raise HTTPException(
                status_code=400,
                detail=f"The {label} is password protected. Please upload an unlocked copy.",
            )
        pages = len(reader.pages)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"The {label} could not be opened. It may be damaged or not a real PDF.",
        ) from exc

    if pages == 0:
        raise HTTPException(status_code=400, detail=f"The {label} has no pages.")
    if pages > settings.max_pdf_pages:
        raise HTTPException(
            status_code=400,
            detail=(
                f"The {label} has {pages} pages. The limit is {settings.max_pdf_pages}."
            ),
        )
    return pdf_bytes
