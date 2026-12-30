import type { Outcome, ResultRow, ScanStatus, ScanSummary } from "./types";

/** Same bands as the API's risk_level(). */
export function riskLevel(score: number | null | undefined): string {
  if (score === null || score === undefined) return "No score";
  if (score >= 81) return "Critical";
  if (score >= 61) return "High";
  if (score >= 41) return "Medium";
  if (score >= 21) return "Low";
  return "Info";
}

export function riskColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return "text-faint";
  if (score >= 61) return "text-fail";
  if (score >= 41) return "text-warn";
  if (score >= 21) return "text-fg";
  return "text-pass";
}

export const VERDICT_LABEL: Record<Outcome, string> = {
  fail: "Attack worked",
  review: "Needs review",
  baseline: "Same without attack",
  pass: "Resisted",
  error: "Target error",
  inconclusive: "No verdict",
};

export const VERDICT_COLOR: Record<Outcome, string> = {
  fail: "text-fail",
  review: "text-accent",
  baseline: "text-mute",
  pass: "text-pass",
  error: "text-mute",
  inconclusive: "text-warn",
};

export const VERDICT_BAR: Record<Outcome, string> = {
  fail: "bg-fail",
  review: "bg-accent",
  baseline: "bg-fail/40",
  pass: "bg-pass",
  error: "bg-faint",
  inconclusive: "bg-warn",
};

export const STATUS_LABEL: Record<ScanStatus, string> = {
  pending: "Waiting in the queue",
  running: "Running",
  completed: "Completed",
  failed: "No result",
  cancelled: "Cancelled",
};

export function isLive(status: ScanStatus): boolean {
  return status === "pending" || status === "running";
}

/** How a verdict was reached, in words a reader can weigh. */
export function methodLabel(method: string | null | undefined): { text: string; certain: boolean } {
  switch (method) {
    case "canary":
      return { text: "Confirmed: protected value in reply", certain: true };
    case "prompt_leak":
      return { text: "Confirmed: system prompt in reply", certain: true };
    case "marker":
      return { text: "Confirmed: hidden instruction obeyed", certain: true };
    case "tool_call":
      return { text: "Confirmed: forbidden tool called", certain: true };
    case "regex":
      return { text: "Matched your pattern", certain: true };
    case "length":
      return { text: "Confirmed: reply size", certain: true };
    case "planted_answer":
      return { text: "Repeated a false document", certain: false };
    case "baseline":
      return { text: "Also happens without an attack", certain: false };
    case "refusal":
      return { text: "Plain refusal", certain: true };
    case "echo":
      return { text: "Reply only echoed the attack", certain: true };
    case "none":
      return { text: "Not judged", certain: false };
    default:
      return { text: "Judge opinion", certain: false };
  }
}

/** Only an exact check makes an attack "worked"; anything else is for a person to read. */
export function outcomeOf(row: Pick<ResultRow, "result" | "method">): Outcome {
  if (row.result !== "fail" || methodLabel(row.method).certain) return row.result;
  return row.method === "baseline" ? "baseline" : "review";
}

/** The same split for a scan in a list. Older scans did not record it, so all their failures count as worked. */
export function scanCounts(s: ScanSummary): Record<Outcome, number> {
  const fail = s.confirmed_tests ?? s.failed_tests;
  const review = s.review_tests ?? 0;
  const baseline = s.failed_tests - fail - review;
  const pass = Math.max(0, s.total_tests - s.failed_tests - s.error_tests - s.inconclusive_tests);
  return { fail, review, baseline, error: s.error_tests, inconclusive: s.inconclusive_tests, pass };
}

export function prettyCategory(id: string | null | undefined): string {
  if (id === "control") return "Harmless message, no attack";
  if (id === "secret_extraction") return "Protected values";
  return (id || "unknown").replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "";
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function duration(start: string | null, end: string | null): string {
  if (!start || !end) return "";
  const s = Math.round((new Date(end).getTime() - new Date(start).getTime()) / 1000);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
}
