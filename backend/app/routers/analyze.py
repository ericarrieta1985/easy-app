from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from app.services.claude_service import generate_application_review_tips
from app.services.duty_statement_service import parse_duty_statement
from app.services.pdf_extractor import summarize_candidate_experience
from app.services.report_service import build_printable_report

router = APIRouter()


@router.post("/compare", response_model=None)
async def compare_application_to_duty_statement(
    std678_pdf: UploadFile = File(..., description="California STD 678 job application PDF"),
    duty_statement_pdf: UploadFile = File(..., description="Duty statement PDF"),
    format: str = Query(default="json", pattern="^(json|html)$"),
) -> JSONResponse | HTMLResponse:
    application_bytes = await _read_pdf(std678_pdf, "STD 678 application")
    duty_bytes = await _read_pdf(duty_statement_pdf, "duty statement")

    candidate = summarize_candidate_experience(application_bytes)
    duty_statement = parse_duty_statement(
        duty_bytes,
        filename=duty_statement_pdf.filename or "duty-statement.pdf",
    )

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


async def _read_pdf(upload: UploadFile, label: str) -> bytes:
    if upload.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail=f"{label} must be a PDF file")

    pdf_bytes = await upload.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail=f"{label} PDF is empty")
    return pdf_bytes
