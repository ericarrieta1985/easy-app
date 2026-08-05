from __future__ import annotations

import json
from io import BytesIO

import pdfplumber
from google import genai
from google.genai import types

from app.config import settings

_GEMINI_TIMEOUT_MS = 45_000


def _gemini_client() -> genai.Client:
    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=_GEMINI_TIMEOUT_MS),
    )


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from a PDF, using Gemini OCR for scanned documents."""
    text = _extract_text_with_pdfplumber(pdf_bytes)
    if len(text.strip()) >= 100:
        return text
    return _extract_text_with_gemini(pdf_bytes)


def extract_bulletin_with_ocr(pdf_bytes: bytes) -> dict[str, object]:
    """Extract structured exam bulletin fields from text or scanned PDFs."""
    text = _extract_text_with_pdfplumber(pdf_bytes)
    if len(text.strip()) >= 100 and "MINIMUM QUALIFICATIONS" in text.upper():
        return {"raw_text": text, "ocr_used": False}

    client = _gemini_client()
    prompt = (
        "This is a California civil service exam bulletin/specification PDF. "
        "Return JSON only with exactly these keys:\n"
        '- "document_title": string\n'
        '- "classifications": array of objects with keys '
        '"title", "minimum_qualifications", "desirable_qualifications"\n'
        '- "job_control_ids": array of 6-digit strings if present\n'
        '- "exam_codes": array of strings\n'
        '- "minimum_qualifications": combined minimum qualifications text for all classifications\n'
        '- "desirable_qualifications": combined desirable qualifications text\n'
        "Preserve the original qualification wording as closely as possible."
    )

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=[
            types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
            prompt,
        ],
        config={"response_mime_type": "application/json"},
    )

    data = json.loads(response.text or "{}")
    return {
        "raw_text": text,
        "ocr_used": True,
        **data,
    }


def _extract_text_with_pdfplumber(pdf_bytes: bytes) -> str:
    chunks: list[str] = []
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                chunks.append(text.strip())
    return "\n\n".join(chunks)


def _extract_text_with_gemini(pdf_bytes: bytes) -> str:
    client = _gemini_client()
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=[
            types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
            (
                "Transcribe the readable text from this PDF. "
                "Preserve section headings like MINIMUM QUALIFICATIONS and classification titles."
            ),
        ],
    )
    return response.text or ""
