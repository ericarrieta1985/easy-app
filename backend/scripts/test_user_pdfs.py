import asyncio
import json
from pathlib import Path

from app.services.calcareers_scraper import scrape_minimum_qualifications
from app.services.pdf_extractor import extract_duty_statement_summary, summarize_candidate_experience

app = summarize_candidate_experience(Path("tests/fixtures/job-application.pdf").read_bytes())
duty = extract_duty_statement_summary(Path("tests/fixtures/duty-statement-ssmiii.pdf").read_bytes())
scraped = asyncio.run(scrape_minimum_qualifications("JC-484266"))

print("=== CANDIDATE ===")
print(
    json.dumps(
        {
            k: app[k]
            for k in [
                "applicant_name",
                "calcareer_id",
                "exam_titles",
                "job_control_id",
                "total_fte_months",
            ]
        },
        indent=2,
    )
)
print("jobs parsed:", len(app["employment_records"]))
for record in app["employment_records"]:
    print(
        f"  {record['position']}. {record['title'][:60]} | "
        f"{record['from_date']} - {record['to_date']} | {record['fte_months']} FTE mo"
    )

print("=== JOB JC-484266 ===")
print(json.dumps(scraped, indent=2))

print("=== DUTY STATEMENT ===")
print(json.dumps(duty, indent=2)[:1500])
