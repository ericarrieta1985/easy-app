import type { CompareResponse } from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// The backend enforces its own ~110s pipeline timeout. We give a little extra
// headroom here so the browser fails with a clear message instead of
// spinning forever if the server hangs, crashes, or is unreachable.
const REQUEST_TIMEOUT_MS = 130_000;

// Free-tier hosting (Render) spins the API down after idling and can take
// 30-60s to wake back up. The very first request after a spin-down sometimes
// gets a hard connection failure instead of just waiting, so we ping /health
// until it responds before sending the real (large, slow) upload.
const WARM_UP_TIMEOUT_MS = 90_000;
const WARM_UP_POLL_INTERVAL_MS = 2_500;
const WARM_UP_PING_TIMEOUT_MS = 8_000;

export type StatusCallback = (label: string) => void;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

async function pingHealth(): Promise<boolean> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), WARM_UP_PING_TIMEOUT_MS);
  try {
    const res = await fetch(`${API_URL}/health`, { signal: controller.signal });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timeoutId);
  }
}

// Polls /health until it succeeds or WARM_UP_TIMEOUT_MS elapses. Never throws;
// if the API still isn't reachable after the timeout, we let the real
// request attempt anyway so its own error handling can take over.
async function warmUpApi(onStatus?: StatusCallback): Promise<void> {
  const deadline = Date.now() + WARM_UP_TIMEOUT_MS;
  let attempt = 0;

  while (Date.now() < deadline) {
    attempt += 1;
    if (await pingHealth()) {
      return;
    }
    onStatus?.(
      attempt === 1
        ? "Waking up the server (it may have been idle)..."
        : "Still waking up the server, almost ready...",
    );
    await sleep(WARM_UP_POLL_INTERVAL_MS);
  }
}

async function postCompare(formData: FormData): Promise<Response> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(`${API_URL}/api/compare`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timeoutId);
  }
}

export async function compareDocuments(
  std678Pdf: File,
  dutyStatementPdf: File,
  onStatus?: StatusCallback,
): Promise<CompareResponse> {
  const formData = new FormData();
  formData.append("std678_pdf", std678Pdf);
  formData.append("duty_statement_pdf", dutyStatementPdf);

  await warmUpApi(onStatus);
  onStatus?.("Reading your documents and generating your review (up to 2 minutes)...");

  let response: Response;
  try {
    response = await postCompare(formData);
  } catch (fetchError) {
    if (isAbortError(fetchError)) {
      throw new Error(
        "The review timed out after 2 minutes with no response from the server. " +
          "The API may be waking up from being idle, or something went wrong. Please try again.",
      );
    }

    // A connection can still drop right as a cold-started instance finishes
    // booting. One short-delayed retry resolves this in practice.
    onStatus?.("Connection dropped, retrying...");
    await sleep(3_000);
    try {
      response = await postCompare(formData);
    } catch (retryError) {
      if (isAbortError(retryError)) {
        throw new Error(
          "The review timed out after 2 minutes with no response from the server. " +
            "The API may be waking up from being idle, or something went wrong. Please try again.",
        );
      }
      throw new Error(
        "Could not reach the Easy App API after retrying. Check your internet connection and try again.",
      );
    }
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
