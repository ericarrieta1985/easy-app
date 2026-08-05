"use client";

import type { CompareResponse } from "@/lib/types";

interface ReviewResultsProps {
  result: CompareResponse;
  onPrint: () => void;
  onDownload: () => void;
}

export function ReviewResults({ result, onPrint, onDownload }: ReviewResultsProps) {
  const { candidate, duty_statement, review } = result;
  const targetTitle =
    duty_statement.classification_title ||
    duty_statement.working_title ||
    "Target Position";

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-4 border-b border-slate-200 pb-6 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <p className="text-sm font-medium uppercase tracking-wide text-brand-700">
            Application Review
          </p>
          <h2 className="mt-2 text-2xl font-semibold text-slate-900">
            {candidate.applicant_name || "Applicant Review"}
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            Comparing against <span className="font-medium text-slate-900">{targetTitle}</span>
            {duty_statement.job_control_id ? ` · JC-${duty_statement.job_control_id}` : ""}
          </p>
        </div>

        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={onPrint}
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Open Printable Review
          </button>
          <button
            type="button"
            onClick={onDownload}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Download HTML
          </button>
        </div>
      </div>

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        <StatCard label="Jobs Parsed" value={String(candidate.employment_records.length)} />
        <StatCard label="Experience (FTE mo)" value={candidate.total_fte_months.toFixed(1)} />
        <StatCard label="Skill Gaps Found" value={String(review.skill_gaps.length)} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <InfoBlock title="Overall Assessment" body={review.overall_assessment} />
        <InfoBlock title="Coverage Summary" body={review.coverage_summary} />
      </div>

      {candidate.licenses_and_certifications ? (
        <div className="mt-6">
          <InfoBlock
            title="Licenses & Certifications Found"
            body={candidate.licenses_and_certifications}
            preserveLineBreaks
          />
        </div>
      ) : null}

      <div className="mt-8">
        <h3 className="text-lg font-semibold text-slate-900">Skills Not Clearly Covered</h3>
        <div className="mt-4 grid gap-4">
          {review.skill_gaps.length === 0 ? (
            <EmptyState text="No major skill gaps were identified." />
          ) : (
            review.skill_gaps.map((gap, index) => (
              <article key={`${gap.skill}-${index}`} className="rounded-xl border border-slate-200 p-4">
                <h4 className="font-semibold text-slate-900">{gap.skill}</h4>
                <p className="mt-2 text-sm text-slate-600">
                  <span className="font-medium text-slate-800">Duty statement:</span>{" "}
                  {gap.duty_statement_reference}
                </p>
                <p className="mt-2 text-sm text-slate-600">
                  <span className="font-medium text-slate-800">Why it may be missing:</span>{" "}
                  {gap.why_missing}
                </p>
                <p className="mt-2 text-sm text-slate-800">
                  <span className="font-medium">Tip:</span> {gap.tip}
                </p>
              </article>
            ))
          )}
        </div>
      </div>

      <div className="mt-8">
        <h3 className="text-lg font-semibold text-slate-900">Experience Presentation Tips</h3>
        <div className="mt-4 grid gap-4">
          {review.experience_tips.length === 0 ? (
            <EmptyState text="No experience rewrite tips were generated." />
          ) : (
            review.experience_tips.map((tip, index) => (
              <article key={`${tip.job_title}-${index}`} className="rounded-xl border border-slate-200 p-4">
                <h4 className="font-semibold text-slate-900">{tip.job_title}</h4>
                <p className="mt-2 text-sm text-slate-600">
                  <span className="font-medium text-slate-800">Current language:</span>{" "}
                  {tip.current_snippet}
                </p>
                <p className="mt-2 text-sm text-slate-600">
                  <span className="font-medium text-slate-800">Suggested approach:</span>{" "}
                  {tip.suggested_approach}
                </p>
                <p className="mt-2 text-sm italic text-slate-700">{tip.example_language}</p>
              </article>
            ))
          )}
        </div>
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <BulletBlock title="Professionalization Tips" items={review.professionalization_tips} />
        <BulletBlock title="Important Reminders" items={review.important_reminders} />
      </div>

      <p className="mt-8 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
        Easy App provides review tips only. It does not rewrite your STD 678 application. Verify
        every suggestion for accuracy before updating your application.
      </p>
    </section>
  );
}

function StatCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function InfoBlock({
  title,
  body,
  preserveLineBreaks,
}: {
  title: string;
  body: string;
  preserveLineBreaks?: boolean;
}) {
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <h3 className="font-semibold text-slate-900">{title}</h3>
      <p
        className={`mt-2 text-sm leading-6 text-slate-700 ${preserveLineBreaks ? "whitespace-pre-line" : ""}`}
      >
        {body}
      </p>
    </div>
  );
}

function BulletBlock({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="rounded-xl border border-slate-200 p-4">
      <h3 className="font-semibold text-slate-900">{title}</h3>
      <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-700">
        {items.map((item, index) => (
          <li key={`${title}-${index}`}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function EmptyState({ text }: { text: string }) {
  return <p className="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-sm text-slate-500">{text}</p>;
}
