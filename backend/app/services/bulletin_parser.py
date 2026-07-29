from __future__ import annotations

import re
from typing import Any

from app.services.pdf_text import extract_bulletin_with_ocr, extract_pdf_text

SECTION_HEADERS = (
    "MINIMUM QUALIFICATIONS",
    "DESIRABLE QUALIFICATIONS",
    "SPECIAL REQUIREMENTS",
    "SCOPE OF THE EXAMINATION",
    "EXAMINATION PLAN",
    "CLASSIFICATION TITLE",
    "DEFINITION",
    "POSITION DESCRIPTION",
    "SALARY",
    "JOB CONTROL",
    "OPENING DATE",
    "CLOSING DATE",
    "CONTACT",
)


def parse_exam_bulletin(pdf_bytes: bytes, filename: str = "") -> dict[str, Any]:
    """Extract structured fields from a California exam bulletin PDF."""
    ocr_payload = extract_bulletin_with_ocr(pdf_bytes)
    text = ocr_payload.get("raw_text") or extract_pdf_text(pdf_bytes)

    if ocr_payload.get("ocr_used"):
        classifications = ocr_payload.get("classifications") or []
        classification_title = _primary_classification_title(classifications, ocr_payload)
        minimum_qualifications = str(ocr_payload.get("minimum_qualifications", "")).strip()
        desirable_qualifications = str(ocr_payload.get("desirable_qualifications", "")).strip()

        if not minimum_qualifications and classifications:
            minimum_qualifications = _combine_classification_minimums(classifications)

        return {
            "filename": filename,
            "classification_title": classification_title,
            "classifications": classifications,
            "minimum_qualifications": _clean_section(minimum_qualifications),
            "desirable_qualifications": _clean_section(desirable_qualifications),
            "special_requirements": "",
            "scope_of_examination": "",
            "job_control_ids": _normalize_id_list(ocr_payload.get("job_control_ids", []), text),
            "exam_codes": _normalize_id_list(ocr_payload.get("exam_codes", []), text),
            "requirements_text": _build_requirements_text(
                classification_title,
                minimum_qualifications,
                desirable_qualifications,
                "",
            ),
            "raw_text_preview": text[:3000],
            "ocr_used": True,
        }

    sections = _split_sections(text)
    classification_title = _find_classification_title(text, sections)
    minimum_qualifications = sections.get("MINIMUM QUALIFICATIONS", "")
    desirable_qualifications = sections.get("DESIRABLE QUALIFICATIONS", "")

    return {
        "filename": filename,
        "classification_title": classification_title,
        "classifications": [],
        "minimum_qualifications": _clean_section(minimum_qualifications),
        "desirable_qualifications": _clean_section(desirable_qualifications),
        "special_requirements": _clean_section(sections.get("SPECIAL REQUIREMENTS", "")),
        "scope_of_examination": _clean_section(sections.get("SCOPE OF THE EXAMINATION", "")),
        "job_control_ids": _find_job_control_ids(text),
        "exam_codes": _find_exam_codes(text),
        "requirements_text": _build_requirements_text(
            classification_title,
            minimum_qualifications,
            desirable_qualifications,
            sections.get("SPECIAL REQUIREMENTS", ""),
        ),
        "raw_text_preview": text[:3000],
        "ocr_used": False,
    }


def _split_sections(text: str) -> dict[str, str]:
    header_pattern = "|".join(re.escape(header) for header in SECTION_HEADERS)
    pattern = re.compile(rf"(?P<header>{header_pattern})\s*\n", re.IGNORECASE)
    matches = list(pattern.finditer(text))
    sections: dict[str, str] = {}

    for index, match in enumerate(matches):
        header = match.group("header").upper()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[header] = text[start:end].strip()

    return sections


def _find_classification_title(text: str, sections: dict[str, str]) -> str:
    definition = sections.get("DEFINITION", "")
    if definition:
        first_line = definition.splitlines()[0].strip()
        if first_line and len(first_line) < 120:
            return first_line

    patterns = [
        r"CLASSIFICATION TITLE\s*\n\s*(.+?)(?:\n|$)",
        r"Examination Bulletin\s*\n\s*(.+?)(?:\n|$)",
        r"for the\s+(.+?)\s+classification",
        r"for the\s+(.+?)\s+series",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            title = _clean_section(match.group(1))
            if title and title.lower() not in {"examination bulletin", "state of california"}:
                return title

    return ""


def _find_job_control_ids(text: str) -> list[str]:
    ids = set(re.findall(r"JC[-\s]?(\d{6})", text, re.IGNORECASE))
    ids.update(re.findall(r"Job Control(?: Id| ID|Number)?[\s:#-]*(\d{6})", text, re.IGNORECASE))
    return sorted(ids)


def _find_exam_codes(text: str) -> list[str]:
    codes = set(re.findall(r"\b([A-Z]{1,4}-\d{3,5})\b", text))
    return sorted(code for code in codes if not code.startswith("STD"))


def _primary_classification_title(
    classifications: list[dict[str, Any]],
    payload: dict[str, object],
) -> str:
    if classifications:
        return str(classifications[0].get("title", "")).strip()
    return str(payload.get("document_title", "")).strip()


def _combine_classification_minimums(classifications: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    for item in classifications:
        title = str(item.get("title", "")).strip()
        minimums = str(item.get("minimum_qualifications", "")).strip()
        if title and minimums:
            chunks.append(f"{title}:\n{minimums}")
        elif minimums:
            chunks.append(minimums)
    return "\n\n".join(chunks)


def _normalize_id_list(values: list[object], text: str) -> list[str]:
    normalized = {str(value).strip() for value in values if str(value).strip()}
    normalized.update(_find_job_control_ids(text))
    return sorted(normalized)


def _build_requirements_text(
    classification_title: str,
    minimum_qualifications: str,
    desirable_qualifications: str,
    special_requirements: str,
) -> str:
    chunks: list[str] = []
    if classification_title:
        chunks.append(f"Classification: {classification_title}")
    if minimum_qualifications:
        chunks.append(f"Minimum Qualifications:\n{minimum_qualifications}")
    if desirable_qualifications:
        chunks.append(f"Desirable Qualifications:\n{desirable_qualifications}")
    if special_requirements:
        chunks.append(f"Special Requirements:\n{special_requirements}")
    return "\n\n".join(chunks)


def _clean_section(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()
