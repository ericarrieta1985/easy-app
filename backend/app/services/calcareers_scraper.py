from __future__ import annotations

import re

import httpx
from bs4 import BeautifulSoup

CALCAREERS_BASE = "https://calcareers.ca.gov/CalHrPublic/Jobs/JobPosting.aspx"


def normalize_job_control_id(job_control_id: str) -> str:
    cleaned = job_control_id.strip().upper()
    if cleaned.startswith("JC-"):
        cleaned = cleaned[3:]
    if not re.fullmatch(r"\d{6}", cleaned):
        raise ValueError("Job Control ID must be exactly 6 digits")
    return cleaned


def build_calcareers_url(job_control_id: str) -> str:
    normalized = normalize_job_control_id(job_control_id)
    return f"{CALCAREERS_BASE}?JobControlId={normalized}"


async def scrape_minimum_qualifications(job_control_id: str) -> dict[str, str]:
    normalized = normalize_job_control_id(job_control_id)
    url = build_calcareers_url(normalized)
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
        response = await client.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; EasyApp/1.0)"},
        )
        response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    page_text = soup.get_text("\n", strip=True)
    is_closed = "Job Posting is no longer available" in response.text

    job_title = _extract_job_title(soup, page_text)
    minimum_qualifications = _extract_minimum_qualifications(page_text)

    return {
        "job_control_id": normalized,
        "url": url,
        "job_title": job_title,
        "is_closed": is_closed,
        "minimum_qualifications_raw": minimum_qualifications,
    }


def _extract_job_title(soup: BeautifulSoup, page_text: str) -> str:
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        return og_title["content"].strip()

    title_tag = soup.find("h1") or soup.find("h2")
    if title_tag:
        title = title_tag.get_text(strip=True)
        if title and title.lower() != "calcareers":
            return title

    match = re.search(r"Job Control Id:\s*(\d{6})\s*(.+)", page_text, re.IGNORECASE)
    if match:
        return match.group(2).strip()

    return "Unknown position"


def _extract_minimum_qualifications(page_text: str) -> str:
    min_qual_match = re.search(
        r"Minimum Qualifications\s*(.*?)(?:Desirable Qualifications|Special Requirements|Additional Information|$)",
        page_text,
        re.IGNORECASE | re.DOTALL,
    )
    if min_qual_match:
        cleaned = min_qual_match.group(1).strip()
        if cleaned and "Nurse Consultant Series" not in cleaned:
            return cleaned

    return ""
