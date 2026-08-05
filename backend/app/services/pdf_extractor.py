from __future__ import annotations

import re
from datetime import date, datetime
from io import BytesIO
from typing import Any

import pdfplumber
from pypdf import PdfReader

from app.services.fte_calculator import calculate_fte_months

EMPLOYMENT_BLOCK_RE = re.compile(
    r"(?P<from>\d{2}/\d{2}/\d{4})\s+(?P<to>Present|\d{2}/\d{2}/\d{4})\s+(?P<title_and_supervisor>.+?)\r?\n"
    r"(?:HOURS PER WEEK COMPANY/STATE AGENCY NAME SUPERVISOR PHONE NUMBER\r?\n)?"
    r"(?P<hours>\d+\+?)\s+(?P<employer>.+?)\s+(?P<phone>\d{10})\r?\n"
    r"(?:TOTAL WORKED ADDRESS\r?\n)?"
    r"(?P<total_line>.+?)\r?\n"
    r"(?:DUTIES PERFORMED\r?\n)?"
    r"(?P<duties>.+?)\r?\n"
    r"REASON FOR LEAVING\r?\n"
    r"(?P<reason>.+?)(?=\r?\n\d{2}/\d{2}/\d{4}\s|\Z)",
    re.DOTALL,
)

APPLICANT_RE = re.compile(
    r"APPLICANT['’]S NAME \(Last\) \(First\) \(M\.I\.\) CALCAREER ID\s*\r?\n"
    r"(?P<last>\S+)\s+(?P<first>\S+)\s+(?P<mi>\S+)\s+(?P<calcareer>\d+)",
    re.IGNORECASE,
)

EXAM_TITLE_RE = re.compile(
    r"EXAMINATION\(S\) OR JOB TITLE\(S\) FOR WHICH YOU ARE APPLYING\s*\r?\n"
    r"(?:PERSONNEL\s*\r?\n)?"
    r"(?P<exam>.+?)(?:\r?\nSTANDARD EMPLOYMENT QUESTIONS|\r?\nUSE ONLY|\Z)",
    re.DOTALL | re.IGNORECASE,
)

JOB_CONTROL_RE = re.compile(r"JC-(\d{6})", re.IGNORECASE)

# The STD 678 "Licenses" table header is stable across form revisions, unlike
# the instructional paragraph above it (which varies in wording/punctuation).
# Anchoring on this header avoids depending on exact dash characters etc.
LICENSES_SECTION_RE = re.compile(
    r"LICENSE\s*/\s*CERTIFICATION\s+NUMBER\s+ISSUE\s+DATE\s+EXPIRATION\s+DATE\r?\n"
    r"(?:TO SATISFY REQUIREMENTS FOR THIS EXAMINATION\r?\n)?"
    r"(?P<body>.+?)(?=\r?\nEMPLOYMENT HISTORY|\Z)",
    re.DOTALL | re.IGNORECASE,
)


def extract_std678_text(pdf_bytes: bytes) -> str:
    """Extract all text from a California STD 678 PDF."""
    chunks: list[str] = []
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                chunks.append(text.strip())
    return "\n\n".join(chunks)


def extract_std678_form_fields(pdf_bytes: bytes) -> dict[str, str]:
    """Extract fillable AcroForm field values from a STD 678 PDF."""
    reader = PdfReader(BytesIO(pdf_bytes))
    fields = reader.get_fields() or {}
    result: dict[str, str] = {}

    for name, field in fields.items():
        raw_value = field.get("/V") if hasattr(field, "get") else None
        if raw_value is None:
            continue
        value = _normalize_field_value(raw_value)
        if value:
            result[name] = value

    return result


def extract_employment_history(pdf_bytes: bytes) -> list[dict[str, Any]]:
    """Parse STD 678 employment blocks from AcroForm fields or flattened text."""
    form_records = _extract_employment_from_form_fields(pdf_bytes)
    if form_records:
        return form_records
    return _extract_employment_from_text(extract_std678_text(pdf_bytes))


def summarize_candidate_experience(pdf_bytes: bytes) -> dict[str, Any]:
    """Build a structured candidate profile from STD 678 form fields or text."""
    fields = extract_std678_form_fields(pdf_bytes)
    text = extract_std678_text(pdf_bytes)
    employment = extract_employment_history(pdf_bytes)
    applicant = _parse_applicant_from_text(text)
    licenses_and_certifications = extract_licenses_and_certifications(text)

    return {
        "applicant_name": _join_name(fields) or applicant["name"],
        "calcareer_id": fields.get("txtCalcareer", "") or applicant["calcareer_id"],
        "email": fields.get("txtEmail", "") or applicant["email"],
        "exam_titles": fields.get("txtExamTitle", "") or applicant["exam_titles"],
        "job_control_id": applicant["job_control_id"],
        "employment_records": employment,
        "licenses_and_certifications": licenses_and_certifications,
        "total_fte_months": round(sum(record["fte_months"] for record in employment), 2),
        "experience_narrative": _build_experience_narrative(
            employment, fields, text, licenses_and_certifications
        ),
    }


def extract_licenses_and_certifications(text: str) -> str:
    """Extract the applicant's self-reported licenses/certificates from the
    STD 678 "Licenses" table (e.g. "Certified Scrum Master", "NMLS", etc.).

    The PDF-to-text conversion of this table is column-order-dependent and
    doesn't cleanly reconstruct rows, so rather than trying to precisely pair
    each license with its number/dates, this keeps every line that contains
    at least one letter (dropping license-number-only lines) and lets the
    downstream AI review read the remaining, mostly-readable text.
    """
    match = LICENSES_SECTION_RE.search(text)
    if not match:
        return ""

    lines = []
    for line in match.group("body").splitlines():
        cleaned = line.strip()
        if not cleaned or not re.search(r"[A-Za-z]", cleaned):
            continue
        lines.append(cleaned)

    return "\n".join(lines)


def extract_duty_statement_summary(pdf_bytes: bytes) -> dict[str, str]:
    """Extract key fields from a CALPIA/state duty statement PDF."""
    text = extract_std678_text(pdf_bytes)

    if "DUTY STATEMENT" in text and "Classification Title:" in text:
        return {
            "classification_title": _clean_line(
                _first_match(text, r"3\.\s*Classification Title:\s*(.+?)\s*4\.")
            ),
            "working_title": _clean_line(
                _first_match(text, r"4\.\s*Proposed Incumbent\( if known\):\s*(.+?)\s*5\.")
            ),
            "position_number": _clean_line(
                _first_match(
                    text,
                    r"5\.\s*Current Position Number\( Agency-Unit-Class-Serial\):\s*(.+?)\s*6\.",
                )
            ),
            "summary": _clean_whitespace(
                _first_match(
                    text,
                    r"majorfunctions:\s*(.+?)\s*(?:\n\s*\d+\.\s*Work Schedule:)",
                )
            ),
            "essential_functions": _clean_whitespace(
                _first_match(text, r"ESSENTIAL FUNCTIONS\s*(.+?)(?:\n\s*\d+\.\s|$)")
            ),
        }

    return {
        "classification_title": _clean_line(
            _first_match(text, r"CIVIL SERVICE CLASSIFICATION:\s*(.+?)(?:WORKING TITLE|$)")
        ),
        "working_title": _clean_line(
            _first_match(text, r"WORKING TITLE:\s*(.+?)(?:\n|NAME OF INCUMBENT)")
        ),
        "position_number": _clean_line(
            _first_match(text, r"POSITION NUMBER:\s*(.+?)(?:\n|OFFICE/SECTION/UNIT)")
        ),
        "summary": _clean_whitespace(
            _first_match(
                text,
                r"Summary Statement:\s*(.+?)(?:\n\s*\d+\.|Percentage Essential Functions)",
            )
        ),
        "essential_functions": _clean_whitespace(
            _first_match(
                text,
                r"Percentage Essential Functions\s*of Duties\s*(.+?)(?:\n\s*4\.|\Z)",
            )
        ),
    }


def _extract_employment_from_form_fields(pdf_bytes: bytes) -> list[dict[str, Any]]:
    fields = extract_std678_form_fields(pdf_bytes)
    records: list[dict[str, Any]] = []

    for index in range(1, 10):
        record = {
            "position": index,
            "from_date": fields.get(f"txtFrom{index}", ""),
            "to_date": fields.get(f"txtTo{index}", ""),
            "title": fields.get(f"txtJob{index}", ""),
            "hours_per_week": _parse_hours(fields.get(f"txtHours{index}", "")),
            "employer": fields.get(f"txtCompany{index}", ""),
            "address": fields.get(f"txtAddress{index}", ""),
            "supervisor_name": fields.get(f"txtSuperName{index}", ""),
            "supervisor_phone": fields.get(f"txtSuperPhone{index}", ""),
            "total_hours": fields.get(f"txtTotal{index}", ""),
            "duties": fields.get(f"txtDuties{index}", ""),
            "reason_for_leaving": fields.get(f"txtLeaving{index}", ""),
        }

        if _employment_record_has_data(record):
            record["fte_months"] = _calculate_record_fte(record)
            records.append(record)

    return records


def _extract_employment_from_text(text: str) -> list[dict[str, Any]]:
    section = _extract_employment_section(text)
    records: list[dict[str, Any]] = []

    for index, match in enumerate(EMPLOYMENT_BLOCK_RE.finditer(section), start=1):
        employer = match.group("employer").strip()
        if _is_invalid_employer(employer):
            continue

        title, supervisor = _split_title_and_supervisor(match.group("title_and_supervisor"))
        if _is_invalid_title(title):
            continue

        record = {
            "position": len(records) + 1,
            "from_date": match.group("from"),
            "to_date": match.group("to"),
            "title": title,
            "hours_per_week": _parse_hours(match.group("hours")),
            "employer": employer,
            "address": match.group("total_line").strip(),
            "supervisor_name": supervisor,
            "supervisor_phone": match.group("phone").strip(),
            "total_hours": match.group("total_line").strip(),
            "duties": _clean_whitespace(match.group("duties")),
            "reason_for_leaving": _clean_whitespace(match.group("reason")),
        }
        record["fte_months"] = _calculate_record_fte(record)
        if record["fte_months"] <= 0 or record["fte_months"] > 600:
            continue
        records.append(record)

    return records


def _extract_employment_section(text: str) -> str:
    start = text.find("EMPLOYMENT HISTORY")
    if start == -1:
        return text

    end_markers = [
        "CalHR Privacy Notice",
        "EQUAL EMPLOYMENT OPPORTUNITY",
        "STD. 678 (REV. 06/2024) Page 9",
    ]
    end = len(text)
    for marker in end_markers:
        marker_index = text.find(marker, start)
        if marker_index != -1:
            end = min(end, marker_index)
    return text[start:end]


def _is_invalid_employer(employer: str) -> bool:
    lowered = employer.lower()
    invalid_tokens = (
        "company/state agency",
        "hours per week",
        "supervisor phone",
        "nmls",
        "certified scrum",
        "iso 9001",
    )
    return any(token in lowered for token in invalid_tokens)


def _is_invalid_title(title: str) -> bool:
    lowered = title.lower()
    return any(
        token in lowered
        for token in ("hours per week", "company/state agency", "supervisor phone", "duties performed")
    )


def _parse_applicant_from_text(text: str) -> dict[str, str]:
    applicant_match = APPLICANT_RE.search(text)
    exam_match = EXAM_TITLE_RE.search(text)
    email_match = re.search(
        r"E-MAIL ADDRESS.*?Work.*?\r?\n(?P<email>\S+@\S+)",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    job_control_match = JOB_CONTROL_RE.search(text)

    name = ""
    calcareer_id = ""
    if applicant_match:
        name = " ".join(
            [
                applicant_match.group("first"),
                applicant_match.group("last"),
                applicant_match.group("mi"),
            ]
        ).strip()
        calcareer_id = applicant_match.group("calcareer")

    exam_titles = _clean_whitespace(exam_match.group("exam")) if exam_match else ""
    exam_titles = exam_titles.replace("USE ONLY", "").strip()

    return {
        "name": name,
        "calcareer_id": calcareer_id,
        "email": email_match.group("email") if email_match else "",
        "exam_titles": exam_titles,
        "job_control_id": job_control_match.group(1) if job_control_match else "",
    }


def _calculate_record_fte(record: dict[str, Any]) -> float:
    start = _parse_std678_date(record["from_date"])
    end = _parse_std678_date(record["to_date"])
    hours = record["hours_per_week"]
    if not start or not end or not hours:
        return 0.0
    return calculate_fte_months(start, end, hours)


def _split_title_and_supervisor(title_and_supervisor: str) -> tuple[str, str]:
    first_line = title_and_supervisor.strip().splitlines()[0].strip()
    parts = first_line.rsplit(" ", 2)
    if len(parts) == 3:
        return parts[0].strip(), f"{parts[1]} {parts[2]}".strip()
    return first_line, ""


def _normalize_field_value(raw_value: Any) -> str:
    value = str(raw_value).strip()
    if value in {"/Off", "Off", ""}:
        return ""
    if value.startswith("(") and value.endswith(")"):
        value = value[1:-1]
    return value.strip()


def _employment_record_has_data(record: dict[str, Any]) -> bool:
    text_fields = (
        "from_date",
        "to_date",
        "title",
        "employer",
        "duties",
        "total_hours",
    )
    return any(str(record[field]).strip() for field in text_fields)


def _parse_hours(value: str) -> float:
    if not value:
        return 0.0
    match = re.search(r"(\d+(?:\.\d+)?)", value.replace(",", ""))
    return float(match.group(1)) if match else 0.0


def _parse_std678_date(value: str) -> date | None:
    if not value:
        return None
    if value.strip().lower() == "present":
        return date.today()

    cleaned = value.strip()
    for fmt in ("%m/%d/%y", "%m/%d/%Y", "%m-%d-%y", "%m-%d-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def _join_name(fields: dict[str, str]) -> str:
    parts = [
        fields.get("txtFirstName", ""),
        fields.get("txtLastName", ""),
        fields.get("txtMiddleInitial", ""),
    ]
    return " ".join(part for part in parts if part).strip()


def _build_experience_narrative(
    employment: list[dict[str, Any]],
    fields: dict[str, str],
    fallback_text: str = "",
    licenses_and_certifications: str = "",
) -> str:
    chunks: list[str] = []

    if fields.get("txtExamTitle"):
        chunks.append(f"Exam/Job titles: {fields['txtExamTitle']}")

    if licenses_and_certifications:
        chunks.append(
            "Licenses and certifications held by the candidate (from the STD 678 "
            f"Licenses section):\n{licenses_and_certifications}"
        )

    for record in employment:
        chunks.append(
            "\n".join(
                [
                    f"Position {record['position']}: {record['title'] or 'Untitled role'}",
                    f"Employer: {record['employer']}",
                    f"Dates: {record['from_date']} to {record['to_date']}",
                    f"Hours per week: {record['hours_per_week'] or 'Unknown'}",
                    f"FTE months: {record['fte_months']}",
                    f"Duties: {record['duties']}",
                ]
            )
        )

    if not employment:
        return fallback_text

    return "\n\n".join(chunks)


def _first_match(text: str, *patterns: str) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1)
    return ""


def _clean_line(value: str) -> str:
    return " ".join(value.split())


def _clean_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()
