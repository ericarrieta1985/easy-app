from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from app.services.claude_service import generate_application_review_tips
from app.services.duty_statement_service import parse_duty_statement
from app.services.pdf_extractor import summarize_candidate_experience
from app.services.report_service import build_printable_report

logger = logging.getLogger("easy_app")

router = APIRouter()

# Overall budget for the blocking PDF-parsing + AI-review pipeline. If this is
# exceeded we fail fast with a clear error instead of hanging the request (and
# the browser) indefinitely.
_PIPELINE_TIMEOUT_SECONDS = 110


@router.post("/compare", response_model=None)
async def compare_application_to_duty_statement(
    std678_pdf: UploadFile = File(..., description="California STD 678 job application PDF"),
    duty_statement_pdf: UploadFile = File(..., description="Duty statement PDF"),
    format: str = Query(default="json", pattern="^(json|html)$"),
) -> JSONResponse | HTMLResponse:
    application_bytes = await _read_pdf(std678_pdf, "STD 678 application")
    duty_bytes = await _read_pdf(duty_statement_pdf, "duty statement")
    duty_filename = duty_statement_pdf.filename or "duty-statement.pdf"

    try:
        candidate, duty_statement, review = await asyncio.wait_for(
            asyncio.to_thread(
                _run_pipeline,
                application_bytes,
                duty_bytes,
                duty_filename,
            ),
            timeout=_PIPELINE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=(
                "The review is taking longer than expected (over "
                f"{_PIPELINE_TIMEOUT_SECONDS} seconds) and was cancelled. This can happen on "
                "the first request after the API has been idle, or with large scanned PDFs. "
                "Please try again."
            ),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    report_html = build_printable_report(candidate, duty_statement, review)
    payload = {
        "candidate": {
            "applicant_name": candidate["applicant_name"],
            "calcareer_id": candidate["calcareer_id"],
            "exam_titles": candidate["exam_titles"],
            "employment_records": candidate["employment_records"],
            "total_fte_months": candidate["total_fte_months"],
        },
        "duty_statement": {
            key: duty_statement[key]
            for key in (
                "filename",
                "job_control_id",
                "classification_title",
                "working_title",
                "position_number",
                "summary",
            )
        },
        "review": review,
        "report_html": report_html,
    }

    if format == "html":
        filename = f"easy-app-review-{candidate['applicant_name'] or 'applicant'}.html".replace(" ", "-")
        return HTMLResponse(
            content=report_html,
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    return JSONResponse(content=payload)


def _run_pipeline(
    application_bytes: bytes,
    duty_bytes: bytes,
    duty_filename: str,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Run the blocking PDF parsing + AI review pipeline on a worker thread.

    Any failure here is translated into a ValueError with a clear,
    user-facing message. The route maps ValueError to a proper HTTP error
    response (with CORS headers) instead of letting a raw library exception
    (a corrupted-PDF parser error, an AI API error, etc.) escape uncaught,
    which would otherwise surface to the browser as an opaque "Failed to
    fetch" / network error rather than a real error message.
    """
    try:
        candidate = summarize_candidate_experience(application_bytes)
    except Exception as exc:
        logger.exception("Failed to read the STD 678 application PDF")
        raise ValueError(
            "Could not read the STD 678 application PDF. Please make sure it is a valid, "
            "non-corrupted PDF file."
        ) from exc

    try:
        duty_statement = parse_duty_statement(duty_bytes, filename=duty_filename)
    except Exception as exc:
        logger.exception("Failed to read the duty statement PDF")
        raise ValueError(
            "Could not read the duty statement PDF. Please make sure it is a valid, "
            "non-corrupted PDF file."
        ) from exc

    if not candidate["experience_narrative"].strip():
        raise HTTPException(
            status_code=400,
            detail="Could not extract employment history from the STD 678 application.",
        )

    if not duty_statement["requirements_narrative"].strip():
        raise HTTPException(
            status_code=400,
            detail="Could not extract duty statement content from the uploaded PDF.",
        )

    try:
        review = generate_application_review_tips(
            candidate_experience=candidate["experience_narrative"],
            duty_statement_text=duty_statement["requirements_narrative"],
        )
    except ValueError:
        raise
    except Exception as exc:
        logger.exception("Failed to generate the AI review")
        # TEMPORARY: surface the exception type/message to help diagnose the
        # live failure. Remove once root-caused.
        raise ValueError(
            "The AI review service failed or is temporarily unavailable. Please try again "
            f"in a moment. [debug: {type(exc).__name__}: {exc}]"
        ) from exc

    return candidate, duty_statement, review


async def _read_pdf(upload: UploadFile, label: str) -> bytes:
    if upload.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail=f"{label} must be a PDF file")

    pdf_bytes = await upload.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail=f"{label} PDF is empty")
    return pdf_bytes
