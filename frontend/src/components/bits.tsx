import { useState } from "react";
import { ChevronDown, Database, Search } from "lucide-react";
import { OUTCOME_LABEL, SEVERITY_STYLE, STATUS_STYLE, fmtDate } from "@/lib/format";
import type { Memory, Severity, Status } from "@/lib/types";
import { cn } from "@/lib/utils";

const pill = "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-mono font-semibold uppercase tracking-wider";

export function SeverityBadge({ s }: { s: Severity }) {
  return <span className={cn(pill, SEVERITY_STYLE[s])} data-testid={`incident-severity-badge-${s}`}>{s}</span>;
}
export function StatusBadge({ s }: { s: Status }) {
  return <span className={cn(pill, STATUS_STYLE[s])} data-testid={`incident-status-badge-${s}`}>{s}</span>;
}

const OP_STYLE: Record<string, string> = {
  retain: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  recall: "bg-cyan-500/10 text-cyan-300 border-cyan-500/30",
  reflect: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  delete: "bg-slate-500/10 text-slate-300 border-slate-500/30",
};
export function OpBadge({ op }: { op: string }) {
  return <span className={cn(pill, OP_STYLE[op] ?? OP_STYLE.delete)}>{op}</span>;
}

const OUTCOME_STYLE: Record<string, string> = {
  suggested: "bg-violet-500/10 text-violet-300 border-violet-500/30",
  approved: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  verified_success: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  failed: "bg-red-500/15 text-red-300 border-red-500/40",
};
export function OutcomeBadge({ o }: { o: string }) {
  return <span className={cn(pill, OUTCOME_STYLE[o])} data-testid={`outcome-badge-${o}`}>{OUTCOME_LABEL[o] ?? o}</span>;
}

const pct = (v: number | null | undefined) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "—");

/** One Hindsight memory, with the retrieval evidence explaining why it was recalled. */
export function MemoryCard({ m, highlighted = false }: { m: Memory; highlighted?: boolean }) {
  const [open, setOpen] = useState(false);
  const md = m.metadata ?? {};
  const outcome = md.outcome;
  return (
    <div
      className={cn(
        "rounded-lg border bg-card/80 p-3 transition-colors duration-150",
        highlighted ? "border-cyan-500/50 shadow-[0_0_0_1px_rgba(34,211,238,0.2)]" : "border-border hover:border-slate-600",
      )}
      data-testid={`memory-node-card-${m.id}`}
    >
      <div className="flex flex-wrap items-center gap-1.5 mb-2">
        <span className={cn(pill, "border-cyan-500/30 text-cyan-300 bg-cyan-500/10")}>{m.type}</span>
        {md.incident_ref && <span className="font-mono text-[11px] text-violet-300">{md.incident_ref}</span>}
        {outcome && outcome !== "unverified" && <OutcomeBadge o={outcome} />}
        {outcome === "unverified" && <span className={cn(pill, "border-slate-500/30 text-slate-300")}>unverified report</span>}
        <span className="ml-auto font-mono text-[11px] text-muted-foreground">rank {pct(m.scores?.final)}</span>
      </div>
      <p className="text-sm leading-relaxed text-slate-200">{m.text}</p>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="mt-2 inline-flex items-center gap-1 text-[11px] font-mono text-muted-foreground hover:text-cyan-300 transition-colors"
        data-testid={`memory-why-toggle-${m.id}`}
      >
        <Search className="size-3" /> Why recalled
        <ChevronDown className={cn("size-3 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 rounded-md bg-black/30 p-2 font-mono text-[11px] text-slate-300">
          <span>semantic match</span><span>{pct(m.scores?.semantic)}</span>
          <span>keyword (BM25)</span><span>{typeof m.scores?.keyword === "number" ? m.scores.keyword.toFixed(2) : "—"}</span>
          <span>final rank score</span><span>{pct(m.scores?.final)}</span>
          <span>entities</span><span className="truncate">{m.entities?.join(", ") || "—"}</span>
          <span>context</span><span className="truncate">{m.context ?? "—"}</span>
          <span>retained</span><span>{fmtDate(m.mentioned_at)}</span>
          <span className="flex items-center gap-1"><Database className="size-3" />document</span><span className="truncate">{m.document_id}</span>
          <span>memory id</span><span className="truncate">{m.id}</span>
        </div>
      )}
    </div>
  );
}

export function EmptyState({ title, hint, testId }: { title: string; hint?: string; testId?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-border p-8 text-center" data-testid={testId}>
      <p className="text-sm text-slate-300">{title}</p>
      {hint && <p className="text-xs text-muted-foreground mt-1">{hint}</p>}
    </div>
  );
}

export function Stat({ label, value, accent, testId, sub }: { label: string; value: string | number; accent: string; testId: string; sub?: string }) {
  return (
    <div className="rounded-lg border border-border bg-card/80 p-4 backdrop-blur" data-testid={testId}>
      <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">{label}</p>
      <p className={cn("text-3xl font-heading font-semibold mt-2 tracking-tight", accent)}>{value}</p>
      {sub && <p className="text-[11px] text-muted-foreground mt-1">{sub}</p>}
    </div>
  );
}
