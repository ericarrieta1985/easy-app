from __future__ import annotations

import re
from typing import Any

from app.services.pdf_text import extract_pdf_text


def parse_duty_statement(pdf_bytes: bytes, filename: str = "") -> dict[str, Any]:
    """Extract position details and duty language from a duty statement PDF."""
    text = extract_pdf_text(pdf_bytes)
    job_control_id = _extract_job_control_id(filename, text)

    parsed = {
        "filename": filename,
        "job_control_id": job_control_id,
        "classification_title": _extract_classification_title(text),
        "working_title": _extract_working_title(text),
        "position_number": _extract_position_number(text),
        "summary": _extract_summary(text),
        "essential_functions": _extract_essential_functions(text),
        "full_text": text,
    }
    parsed["requirements_narrative"] = _build_requirements_narrative(parsed)
    return parsed


def _build_requirements_narrative(parsed: dict[str, Any]) -> str:
    chunks: list[str] = []
    if parsed["classification_title"]:
        chunks.append(f"Classification: {parsed['classification_title']}")
    if parsed["working_title"]:
        chunks.append(f"Working Title: {parsed['working_title']}")
    if parsed["position_number"]:
        chunks.append(f"Position Number: {parsed['position_number']}")
    if parsed["summary"]:
        chunks.append(f"Position Summary:\n{parsed['summary']}")
    if parsed["essential_functions"]:
        chunks.append(f"Essential Functions:\n{parsed['essential_functions']}")
    if not chunks:
        chunks.append(parsed["full_text"][:12000])
    return "\n\n".join(chunks)


def _extract_job_control_id(filename: str, text: str) -> str:
    filename_match = re.search(r"JC[-_]?(\d{6})", filename, re.IGNORECASE)
    if filename_match:
        return filename_match.group(1)
    text_match = re.search(r"JC[-\s]?(\d{6})", text, re.IGNORECASE)
    return text_match.group(1) if text_match else ""


def _extract_classification_title(text: str) -> str:
    patterns = [
        r"3\.\s*Classification Title:\s*(.+?)\s*4\.",
        r"CIVIL SERVICE CLASSIFICATION:\s*(.+?)(?:WORKING TITLE|$)",
        r"Classification Title:\s*(.+?)(?:\n|Proposed Incumbent|Working Title)",
    ]
    return _first_match(text, patterns)


def _extract_working_title(text: str) -> str:
    patterns = [
        r"WORKING TITLE:\s*(.+?)(?:\n|NAME OF INCUMBENT|POSITION NUMBER)",
        r"4\.\s*Proposed Incumbent\( if known\):\s*(.+?)\s*5\.",
    ]
    return _first_match(text, patterns)


def _extract_position_number(text: str) -> str:
    patterns = [
        r"5\.\s*Current Position Number\( Agency-Unit-Class-Serial\):\s*(.+?)\s*6\.",
        r"POSITION NUMBER:\s*(.+?)(?:\n|OFFICE/SECTION/UNIT)",
        r"Position Number\s*\n\s*(\d{3}-\d{3}-\d{4}-\d{3})",
    ]
    return _first_match(text, patterns)


def _extract_summary(text: str) -> str:
    patterns = [
        r"majorfunctions:\s*(.+?)(?:\n\s*\d+\.\s*Work Schedule:|\n\s*9\.)",
        r"Summary Statement:\s*(.+?)(?:\n\s*\d+\.|Percentage Essential Functions)",
        r"describe the position(?:'|’)s organization setting and major functions:\s*(.+?)(?:\n\s*\d+\.)",
    ]
    return _clean_whitespace(_first_match(text, patterns))


def _extract_essential_functions(text: str) -> str:
    patterns = [
        r"ESSENTIAL FUNCTIONS\s*(.+?)(?:\n\s*\d+\.\s*Work Environment|\nBL \d+|\Z)",
        r"Percentage Essential Functions\s*of Duties\s*(.+?)(?:\n\s*4\.|\Z)",
        r"10\.\s*Indicate the duties and responsibilities assigned to the position(.+?)(?:\n\s*11\.|\Z)",
    ]
    return _clean_whitespace(_first_match(text, patterns))


def _first_match(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return _clean_line(match.group(1))
    return ""


def _clean_line(value: str) -> str:
    return " ".join(value.split())


def _clean_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()
