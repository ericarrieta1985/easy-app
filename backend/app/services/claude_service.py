from __future__ import annotations

import json
import re

import anthropic

from app.config import settings


def generate_application_review_tips(
    candidate_experience: str,
    duty_statement_text: str,
) -> dict[str, object]:
    """Compare an STD 678 application against a duty statement and return review tips."""
    # max_retries=0 so a slow/failed call surfaces our own clear error message
    # quickly instead of the SDK silently retrying and doubling the wait time
    # (which could otherwise blow past the route's overall pipeline timeout).
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        timeout=90.0,
        max_retries=0,
    )
    prompt = (
        "You are a California civil service application coach.\n"
        "Compare the candidate's STD 678 application content against the duty statement.\n"
        "The candidate application may list licenses/certifications (e.g. PMP, Scrum Master, "
        "notary, driver's license) in addition to employment history. Treat these as real "
        "evidence of qualifications: if a certification is directly relevant to a duty or skill "
        "in the duty statement, count it toward coverage and mention it by name in the "
        "coverage summary or an experience tip instead of listing that duty as a gap.\n"
        "Do NOT rewrite the application. Provide review tips only.\n"
        "Do NOT invent experience the candidate does not have.\n"
        "Respond with valid JSON only. Do not use markdown fences.\n"
        "Use exactly these keys:\n"
        '- "overall_assessment": short summary of alignment\n'
        '- "coverage_summary": how well the application covers the duty statement\n'
        '- "skill_gaps": array of objects with keys '
        '"skill", "duty_statement_reference", "why_missing", "tip"\n'
        '- "experience_tips": array of objects with keys '
        '"job_title", "current_snippet", "suggested_approach", "example_language"\n'
        '- "professionalization_tips": array of strings with tone/clarity/structure advice\n'
        '- "important_reminders": array of strings reminding the user to verify accuracy '
        "and not copy suggestions blindly\n\n"
        f"CANDIDATE APPLICATION:\n{candidate_experience}\n\n"
        f"DUTY STATEMENT:\n{duty_statement_text}"
    )

    message = client.messages.create(
        model=settings.anthropic_model,
        max_tokens=6000,
        messages=[{"role": "user", "content": prompt}],
    )

    text = _extract_text(message)
    return _parse_json_response(text)


def _extract_text(message: anthropic.types.Message) -> str:
    chunks: list[str] = []
    for block in message.content:
        if block.type == "text":
            chunks.append(block.text)
    return "\n".join(chunks).strip() or "{}"


def _parse_json_response(text: str) -> dict[str, object]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise ValueError("Claude returned a response that could not be parsed as JSON.")
