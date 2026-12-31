"""Tests for usage limits, file checks and AI response checks.

All data is made up and no real AI service is called.
"""

from __future__ import annotations

import json
import os
import time
from io import BytesIO

os.environ["GEMINI_API_KEY"] = "test-not-a-real-key"
os.environ["ANTHROPIC_API_KEY"] = "test-not-a-real-key"

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.config import settings
from app.main import app
from app.routers import analyze
from app.services import claude_service
from app.services.rate_limiter import WINDOW_SECONDS, RateLimiter, limiter

ORIGIN = "http://localhost:3000"

REVIEW = {
    "overall_assessment": "Aligned.",
    "coverage_summary": "Covered.",
    "skill_gaps": [
        {"skill": "Budgets", "duty_statement_reference": "10%", "why_missing": "Absent.", "tip": "Add it."}
    ],
    "experience_tips": [
        {"job_title": "Analyst", "current_snippet": "", "suggested_approach": "Be specific.", "example_language": "Led."}
    ],
    "professionalization_tips": ["Be concise."],
    "important_reminders": ["Verify."],
}


def make_pdf(pages: int = 1, password: str | None = None, owner: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    if password is not None:
        writer.encrypt(user_password=password, owner_password=owner or password)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.fixture
def pipeline_calls(monkeypatch):
    calls = []

    def fake_pipeline(*args):
        calls.append(args)
        candidate = {
            "applicant_name": "Test Person",
            "calcareer_id": "",
            "exam_titles": "",
            "employment_records": [],
            "licenses_and_certifications": "",
            "total_fte_months": 0,
        }
        duty = dict.fromkeys(
            ["filename", "job_control_id", "classification_title", "working_title", "position_number", "summary"],
            "",
        )
        return candidate, duty, REVIEW

    monkeypatch.setattr(analyze, "_run_pipeline", fake_pipeline)
    limiter.reset()
    yield calls
    limiter.reset()


client = TestClient(app)


def post(application: bytes | None = None, ip: str = "203.0.113.1", **headers):
    return client.post(
        "/api/compare",
        files={
            "std678_pdf": ("a.pdf", make_pdf() if application is None else application, "application/pdf"),
            "duty_statement_pdf": ("d.pdf", make_pdf(), "application/pdf"),
        },
        headers={"cf-connecting-ip": ip, "origin": ORIGIN, **headers},
    )


def test_visitor_limit(pipeline_calls):
    assert [post().status_code for _ in range(5)] == [200] * 5
    blocked = post()
    assert blocked.status_code == 429
    assert "limit of 5 reviews" in blocked.json()["detail"]
    assert blocked.headers["access-control-allow-origin"] == ORIGIN
    assert len(pipeline_calls) == 5
    assert post(ip="203.0.113.2").status_code == 200


def test_forwarded_for_cannot_dodge_the_limit(pipeline_calls):
    codes = [post(**{"x-forwarded-for": f"198.51.100.{n}"}).status_code for n in range(6)]
    assert codes[-1] == 429


def test_ipv6_addresses_in_one_network_share_a_limit(pipeline_calls):
    codes = [post(ip=f"2001:db8:1:2::{n}").status_code for n in range(1, 7)]
    assert codes[-1] == 429


def test_total_limit(pipeline_calls):
    codes = [post(ip=f"198.51.100.{n}").status_code for n in range(settings.rate_limit_total)]
    assert set(codes) == {200}
    blocked = post(ip="192.0.2.9")
    assert blocked.status_code == 429
    assert "Easy App has reached its limit" in blocked.json()["detail"]


def test_limit_expires_after_24_hours():
    now = [1000.0]
    local = RateLimiter(clock=lambda: now[0])
    for _ in range(5):
        local.acquire("v")
    with pytest.raises(Exception):
        local.acquire("v")
    now[0] += WINDOW_SECONDS
    local.acquire("v")


@pytest.mark.parametrize(
    "content, status, message",
    [
        (b"not a pdf", 400, "not a real PDF"),
        (b"%PDF-1.7 broken", 400, "could not be opened"),
        (b"%PDF-" + b"0" * (10 * 1024 * 1024), 413, "larger than 10 MB"),
        (make_pdf(41), 400, "41 pages"),
        (make_pdf(password="secret"), 400, "password protected"),
    ],
    ids=["not-pdf", "damaged", "too-big", "too-many-pages", "locked"],
)
def test_bad_files_are_rejected_without_using_a_review(pipeline_calls, content, status, message):
    for _ in range(6):
        response = post(content)
        assert response.status_code == status
        assert message in response.json()["detail"]
    assert pipeline_calls == []
    assert post().status_code == 200


@pytest.mark.parametrize("content", [make_pdf(40), make_pdf(password="", owner="owner")], ids=["40-pages", "empty-password"])
def test_acceptable_files(pipeline_calls, content):
    assert post(content).status_code == 200


def test_oversized_request_is_rejected_early(pipeline_calls):
    response = post(b"0" * (22 * 1024 * 1024))
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == ORIGIN


def test_oversized_chunked_request_is_rejected(pipeline_calls):
    def body():
        yield b'--x\r\nContent-Disposition: form-data; name="std678_pdf"; filename="a.pdf"\r\n\r\n'
        for _ in range(23):
            yield b"0" * (1024 * 1024)

    response = client.post(
        "/api/compare",
        content=body(),
        headers={"content-type": "multipart/form-data; boundary=x", "origin": ORIGIN},
    )
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert pipeline_calls == []


@pytest.fixture
def replies(monkeypatch):
    queue: list[str] = []
    sent: list[str] = []

    def fake_request(*args):
        sent.append(queue[0])
        return queue.pop(0)

    monkeypatch.setattr(claude_service, "_request_review", fake_request)
    return queue, sent


def generate(seconds: float = 110):
    return claude_service.generate_application_review_tips("experience", "duties", time.monotonic() + seconds)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not json",
        "{broken}",
        "[]",
        "{}",
        json.dumps({k: v for k, v in REVIEW.items() if k != "skill_gaps"}),
        json.dumps({**REVIEW, "skill_gaps": [{"skill": "x"}]}),
        json.dumps({**REVIEW, "important_reminders": "text"}),
        json.dumps({**REVIEW, "overall_assessment": ""}),
    ],
)
def test_incomplete_response_is_retried_once(replies, bad):
    queue, sent = replies
    queue.extend([bad, json.dumps(REVIEW)])
    assert generate() == REVIEW
    assert len(sent) == 2


def test_two_bad_responses_give_a_clear_error(replies):
    queue, sent = replies
    queue.extend(["{}", "{}", json.dumps(REVIEW)])
    with pytest.raises(ValueError, match="came back incomplete"):
        generate()
    assert len(sent) == 2


def test_no_retry_when_time_is_short(replies):
    queue, sent = replies
    queue.extend(["{}", json.dumps(REVIEW)])
    with pytest.raises(ValueError, match="came back incomplete"):
        generate(seconds=10)
    assert len(sent) == 1


def test_real_pipeline_passes_through_to_the_review(monkeypatch, replies):
    queue, sent = replies
    queue.extend(["{}", json.dumps(REVIEW)])
    monkeypatch.setattr(
        analyze,
        "summarize_candidate_experience",
        lambda _: {
            "applicant_name": "Test Person",
            "calcareer_id": "",
            "exam_titles": "",
            "employment_records": [],
            "licenses_and_certifications": "",
            "total_fte_months": 0,
            "experience_narrative": "Made-up experience",
        },
    )
    monkeypatch.setattr(
        analyze,
        "parse_duty_statement",
        lambda _, filename: {
            "filename": filename,
            "job_control_id": "",
            "classification_title": "Analyst",
            "working_title": "",
            "position_number": "",
            "summary": "",
            "requirements_narrative": "Made-up duties",
        },
    )
    limiter.reset()
    response = post()
    assert response.status_code == 200
    assert response.json()["review"] == REVIEW
    assert len(sent) == 2
