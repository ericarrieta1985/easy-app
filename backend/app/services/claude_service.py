from __future__ import annotations

import json
import logging
import re
import time

import anthropic
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.config import settings
from app.knowledge.calhr_hiring_guide import CALHR_HIRING_METHODOLOGY


logger = logging.getLogger("easy_app")

_MAX_ATTEMPTS = 2
_CHUNK_TIMEOUT_SECONDS = 90.0
# Do not start a retry with less time than this left.
_MIN_RETRY_SECONDS = 20.0
_INCOMPLETE_MESSAGE = "The AI review came back incomplete. Please try again in a moment."


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True)


class _SkillGap(_Strict):
    skill: str = Field(min_length=1)
    duty_statement_reference: str
    why_missing: str
    tip: str = Field(min_length=1)


class _ExperienceTip(_Strict):
    job_title: str = Field(min_length=1)
    current_snippet: str
    suggested_approach: str = Field(min_length=1)
    example_language: str


class _Review(_Strict):
    overall_assessment: str = Field(min_length=1)
    coverage_summary: str = Field(min_length=1)
    skill_gaps: list[_SkillGap]
    experience_tips: list[_ExperienceTip]
    professionalization_tips: list[str]
    important_reminders: list[str]


def generate_application_review_tips(
    candidate_experience: str,
    duty_statement_text: str,
    deadline: float,
) -> dict[str, object]:
    """Compare an STD 678 application against a duty statement and return review tips."""
    # max_retries=0 so a slow/failed call surfaces our own clear error message
    # quickly instead of the SDK silently retrying and doubling the wait time
    # (which could otherwise blow past the route's overall pipeline timeout).
    #
    # timeout=90.0 here bounds the gap between streamed chunks (see stream()
    # call below), not the total response time. A non-streaming request has to
    # wait for the entire whole response in one read, so as the prompt
    # (and therefore generation time) grows, it eventually exceeds any fixed
    # timeout even though the model is actively responding the whole time.
    # Streaming avoids that: as long as tokens keep arriving within 90s of
    # each other, the call proceeds no matter how long it takes overall. The
    # route's own asyncio.wait_for pipeline timeout is still the real backstop
    # against a truly stuck request.
    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        timeout=_CHUNK_TIMEOUT_SECONDS,
        max_retries=0,
    )

    system_prompt = (
        "You are a California civil service application coach who reviews STD 678 "
        "applications against duty statements using the real methodology California "
        "departments use to screen applicants, summarized below.\n\n"
        f"{CALHR_HIRING_METHODOLOGY}"
    )

    prompt = (
        "Compare the candidate's STD 678 application content against the duty statement, "
        "applying the state hiring methodology above.\n"
        "The candidate application may list licenses/certifications (e.g. PMP, Scrum Master, "
        "notary, driver's license) in addition to employment history. Treat these as real "
        "evidence of qualifications: if a certification is directly relevant to a duty or skill "
        "in the duty statement, count it toward coverage and mention it by name in the "
        "coverage summary or an experience tip instead of listing that duty as a gap.\n"
        "Do NOT rewrite the application. Provide review tips only.\n"
        "Do NOT invent experience the candidate does not have.\n"
        "Be concise. Every field below should be at most 2-3 sentences. List at most the 5 "
        "most important skill gaps and the 5 most important experience tips -- prioritize "
        "quality and relevance over completeness.\n"
        "Respond with valid JSON only. Do not use markdown fences.\n"
        "Use exactly these keys:\n"
        '- "overall_assessment": short summary of alignment (2-3 sentences)\n'
        '- "coverage_summary": how well the application covers the duty statement (2-3 sentences)\n'
        '- "skill_gaps": array of at most 5 objects with keys '
        '"skill", "duty_statement_reference", "why_missing", "tip" (each value 1-2 sentences)\n'
        '- "experience_tips": array of at most 5 objects with keys '
        '"job_title", "current_snippet", "suggested_approach", "example_language" '
        "(each value 1-2 sentences)\n"
        '- "professionalization_tips": array of at most 4 short strings with tone/clarity/'
        "structure advice\n"
        '- "important_reminders": array of at most 3 short strings reminding the user to '
        "verify accuracy and not copy suggestions blindly\n\n"
        f"CANDIDATE APPLICATION:\n{candidate_experience}\n\n"
        f"DUTY STATEMENT:\n{duty_statement_text}"
    )

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        started = time.monotonic()
        remaining = deadline - started
        if remaining <= 0:
            break
        text = _request_review(
            client.with_options(timeout=min(_CHUNK_TIMEOUT_SECONDS, remaining)),
            system_prompt,
            prompt,
            deadline,
        )
        try:
            return _parse_review(text)
        except ValueError as exc:
            logger.warning("Incomplete AI review on attempt %d: %s", attempt, type(exc).__name__)
        # A retry is likely to take about as long as the attempt that just ran.
        now = time.monotonic()
        if deadline - now < max(_MIN_RETRY_SECONDS, now - started):
            break

    raise ValueError(_INCOMPLETE_MESSAGE)


def _request_review(client, system_prompt: str, prompt: str, deadline: float) -> str:
    chunks: list[str] = []
    with client.messages.stream(
        model=settings.anthropic_model,
        # Thinking is always on for this model and counts toward max_tokens.
        # Low effort keeps it short enough to finish within the time limit.
        max_tokens=16000,
        extra_body={"output_config": {"effort": "low"}},
        system=system_prompt,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for chunk in stream.text_stream:
            chunks.append(chunk)
            # Stop paying for output nobody is still waiting for.
            if time.monotonic() > deadline:
                raise ValueError("The review took too long. Please try again.")
    return "".join(chunks).strip()


def _parse_review(text: str) -> dict[str, object]:
    """Return the review only if every part the screens rely on is present."""
    data = _parse_json_response(text)
    try:
        return _Review.model_validate(data).model_dump()
    except ValidationError as exc:
        raise ValueError(_INCOMPLETE_MESSAGE) from exc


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
