import { ApiError } from "./api";
import type { Severity, Status } from "./types";

export const incRef = (ref: number) => `INC-${ref}`;

export function fmtDate(iso: string | null | undefined, withTime = true): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return withTime
    ? d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function errMsg(e: unknown): string {
  if (e instanceof ApiError) {
    const b = e.body as { detail?: unknown } | null;
    if (typeof b?.detail === "string") return b.detail;
    if (Array.isArray(b?.detail)) return "Please check the highlighted fields — some values are invalid.";
    return `Request failed (${e.status})`;
  }
  return e instanceof Error ? e.message : "Something went wrong";
}

export const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "bg-red-500/15 text-red-300 border-red-500/40",
  high: "bg-orange-500/15 text-orange-300 border-orange-500/40",
  medium: "bg-yellow-500/15 text-yellow-200 border-yellow-500/40",
  low: "bg-sky-500/15 text-sky-300 border-sky-500/40",
};

export const STATUS_STYLE: Record<Status, string> = {
  new: "bg-violet-500/15 text-violet-300 border-violet-500/40",
  investigating: "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
  resolved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  closed: "bg-slate-500/15 text-slate-300 border-slate-500/40",
};

export const OUTCOME_LABEL: Record<string, string> = {
  suggested: "AI suggested",
  approved: "Engineer approved",
  verified_success: "Verified success",
  failed: "Failed",
};

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
export const STATUSES: Status[] = ["new", "investigating", "resolved", "closed"];
export const ENVIRONMENTS = ["production", "staging", "development", "qa"] as const;
