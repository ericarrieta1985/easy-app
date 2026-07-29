import type { CompareResponse } from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function compareDocuments(
  std678Pdf: File,
  dutyStatementPdf: File,
): Promise<CompareResponse> {
  const formData = new FormData();
  formData.append("std678_pdf", std678Pdf);
  formData.append("duty_statement_pdf", dutyStatementPdf);

  const response = await fetch(`${API_URL}/api/compare`, {
    method: "POST",
    body: formData,
  });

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
