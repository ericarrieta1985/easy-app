from __future__ import annotations

import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.services.bulletin_parser import parse_exam_bulletin
from app.services.gemini_service import parse_job_requirements

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_ROOT / "data" / "bulletins"
INDEX_PATH = DATA_DIR / "index.json"


def list_bulletins() -> list[dict[str, Any]]:
    return sorted(_load_index(), key=lambda item: item["uploaded_at"], reverse=True)


def get_bulletin(bulletin_id: str) -> dict[str, Any] | None:
    return next((item for item in _load_index() if item["id"] == bulletin_id), None)


def delete_bulletin(bulletin_id: str) -> bool:
    index = _load_index()
    remaining = [item for item in index if item["id"] != bulletin_id]
    if len(remaining) == len(index):
        return False

    removed = next(item for item in index if item["id"] == bulletin_id)
    pdf_path = DATA_DIR / removed["stored_filename"]
    if pdf_path.exists():
        pdf_path.unlink()

    _save_index(remaining)
    return True


def save_bulletins(files: list[tuple[str, bytes]]) -> list[dict[str, Any]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    index = _load_index()
    saved: list[dict[str, Any]] = []

    for original_filename, pdf_bytes in files:
        bulletin_id = str(uuid.uuid4())
        stored_filename = f"{bulletin_id}.pdf"
        pdf_path = DATA_DIR / stored_filename
        pdf_path.write_bytes(pdf_bytes)

        parsed = parse_exam_bulletin(pdf_bytes, filename=original_filename)
        structured = parse_job_requirements(parsed["requirements_text"]) if parsed["requirements_text"] else {
            "education_required": "",
            "experience_required": "",
        }

        record = {
            "id": bulletin_id,
            "filename": original_filename,
            "stored_filename": stored_filename,
            "uploaded_at": datetime.now(UTC).isoformat(),
            **parsed,
            "education_required": structured["education_required"],
            "experience_required": structured["experience_required"],
        }
        index.append(record)
        saved.append(_public_record(record))

    _save_index(index)
    return saved


def find_bulletin_for_job_control(job_control_id: str) -> dict[str, Any] | None:
    normalized = job_control_id.removeprefix("JC-").removeprefix("jc-")
    for bulletin in _load_index():
        if normalized in bulletin.get("job_control_ids", []):
            return bulletin
    return None


def get_requirements_from_bulletins(bulletin_ids: list[str]) -> dict[str, Any]:
    index = _load_index()
    selected = [item for item in index if item["id"] in bulletin_ids]
    if not selected:
        raise ValueError("No matching exam bulletins found")

    requirements_text = "\n\n---\n\n".join(
        bulletin["requirements_text"] for bulletin in selected if bulletin.get("requirements_text")
    )
    structured = parse_job_requirements(requirements_text) if requirements_text else {
        "education_required": "",
        "experience_required": "",
    }

    return {
        "bulletin_ids": [bulletin["id"] for bulletin in selected],
        "bulletins": [_public_record(bulletin) for bulletin in selected],
        "requirements_text": requirements_text,
        "education_required": structured["education_required"],
        "experience_required": structured["experience_required"],
    }


def _load_index() -> list[dict[str, Any]]:
    if not INDEX_PATH.exists():
        return []
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def _save_index(records: list[dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(records, indent=2), encoding="utf-8")


def _public_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in {"stored_filename", "raw_text_preview"}
    }


def clear_all_bulletins() -> None:
    index = _load_index()
    for record in index:
        pdf_path = DATA_DIR / record["stored_filename"]
        if pdf_path.exists():
            pdf_path.unlink()
    _save_index([])


def reset_store_for_tests() -> None:
    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)
