from __future__ import annotations

import json

from google import genai
from google.genai import types

from app.config import settings


def parse_job_requirements(raw_text: str) -> dict[str, str]:
    """Use Gemini to structure messy CalCareers qualification text."""
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=45_000),
    )
    prompt = (
        "Extract California civil service job requirements from the text below. "
        "Return JSON only with exactly these keys:\n"
        '- "education_required"\n'
        '- "experience_required"\n'
        "Keep wording close to the source. Use empty strings if a section is missing.\n\n"
        f"TEXT:\n{raw_text}"
    )

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config={"response_mime_type": "application/json"},
    )

    text = response.text or "{}"
    data = json.loads(text)
    return {
        "education_required": str(data.get("education_required", "")).strip(),
        "experience_required": str(data.get("experience_required", "")).strip(),
    }
