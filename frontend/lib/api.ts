import type { CompareResponse } from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// The backend enforces its own ~110s pipeline timeout. We give a little extra
// headroom here so the browser fails with a clear message instead of
// spinning forever if the server hangs, crashes, or is unreachable.
const REQUEST_TIMEOUT_MS = 130_000;

export async function compareDocuments(
  std678Pdf: File,
  dutyStatementPdf: File,
): Promise<CompareResponse> {
  const formData = new FormData();
  formData.append("std678_pdf", std678Pdf);
  formData.append("duty_statement_pdf", dutyStatementPdf);

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/compare`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
  } catch (fetchError) {
    if (fetchError instanceof DOMException && fetchError.name === "AbortError") {
      throw new Error(
        "The review timed out after 2 minutes with no response from the server. " +
          "The API may be waking up from being idle, or something went wrong. Please try again.",
      );
    }
    throw new Error(
      "Could not reach the Easy App API. Check your internet connection and try again.",
    );
  } finally {
    clearTimeout(timeoutId);
  }

  if (!response.ok) {
    let detail = "Unable to generate review.";
    try {
      const payload = (await response.json()) as { detail?: string | { msg?: string }[] };
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (Array.isArray(payload.detail) && payload.detail[0]?.msg) {
        detail = payload.detail[0].msg;
      }
    } catch {
      detail = await response.text();
    }
    throw new Error(detail);
  }

  return response.json() as Promise<CompareResponse>;
}

export function openPrintableReport(reportHtml: string, applicantName: string) {
  const printWindow = window.open("", "_blank");
  if (!printWindow) {
    throw new Error("Pop-up blocked. Allow pop-ups to open the printable review.");
  }

  printWindow.document.open();
  printWindow.document.write(reportHtml);
  printWindow.document.close();
  printWindow.document.title = `Easy App Review - ${applicantName || "Applicant"}`;
  printWindow.focus();
}

export function downloadReportHtml(reportHtml: string, applicantName: string) {
  const blob = new Blob([reportHtml], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `easy-app-review-${(applicantName || "applicant").replace(/\s+/g, "-").toLowerCase()}.html`;
  anchor.click();
  URL.revokeObjectURL(url);
}
