"use client";

import { useState } from "react";

import { ReviewResults } from "@/components/ReviewResults";
import { UploadPanel } from "@/components/UploadPanel";
import { compareDocuments, downloadReportHtml, openPrintableReport } from "@/lib/api";
import type { CompareResponse } from "@/lib/types";

const INITIAL_PROGRESS_LABEL = "Connecting to the server...";

export function Dashboard() {
  const [applicationPdf, setApplicationPdf] = useState<File | null>(null);
  const [dutyStatementPdf, setDutyStatementPdf] = useState<File | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [progressLabel, setProgressLabel] = useState(INITIAL_PROGRESS_LABEL);

  const canSubmit = applicationPdf && dutyStatementPdf && !isLoading;

  async function handleSubmit() {
    if (!applicationPdf || !dutyStatementPdf) {
      return;
    }

    setIsLoading(true);
    setError(null);
    setProgressLabel(INITIAL_PROGRESS_LABEL);

    try {
      const response = await compareDocuments(applicationPdf, dutyStatementPdf, setProgressLabel);
      setResult(response);
    } catch (submitError) {
      setResult(null);
      setError(submitError instanceof Error ? submitError.message : "Something went wrong.");
    } finally {
      setIsLoading(false);
      setProgressLabel(INITIAL_PROGRESS_LABEL);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-8">
      <section className="grid gap-6 lg:grid-cols-2">
        <UploadPanel
          label="STD 678 Application"
          description="Upload your completed California Examination / Employment Application."
          file={applicationPdf}
          onFileChange={setApplicationPdf}
        />
        <UploadPanel
          label="Duty Statement"
          description="Upload the duty statement PDF for the target position. Filenames like JC-484266.pdf work well."
          file={dutyStatementPdf}
          onFileChange={setDutyStatementPdf}
        />
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Generate Review</h2>
            <p className="mt-1 text-sm text-slate-600">
              Easy App compares your application to the duty statement and produces a printable tips
              document. It does not rewrite your application.
            </p>
          </div>
          <button
            type="button"
            disabled={!canSubmit}
            onClick={handleSubmit}
            className="rounded-lg bg-brand-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {isLoading ? "Analyzing..." : "Generate Review"}
          </button>
        </div>

        {isLoading ? (
          <p className="mt-4 flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
            <span
              className="h-3.5 w-3.5 shrink-0 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600"
              aria-hidden
            />
            {progressLabel}
          </p>
        ) : null}

        {error ? (
          <p className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </p>
        ) : null}
      </section>

      {result ? (
        <ReviewResults
          result={result}
          onPrint={() =>
            openPrintableReport(result.report_html, result.candidate.applicant_name)
          }
          onDownload={() =>
            downloadReportHtml(result.report_html, result.candidate.applicant_name)
          }
        />
      ) : null}
    </div>
  );
}
