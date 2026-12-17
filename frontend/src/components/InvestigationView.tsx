import { AlertTriangle, CheckCircle2, CircleHelp, FileSearch, GitBranch, ShieldCheck, Wrench } from "lucide-react";
import { MemoryCard } from "@/components/bits";
import type { InvestigationOut } from "@/lib/types";
import { fmtDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const REL_STYLE: Record<string, string> = {
  same_failure: "text-emerald-300 border-emerald-500/40 bg-emerald-500/10",
  similar_symptoms: "text-cyan-300 border-cyan-500/40 bg-cyan-500/10",
  different_failure: "text-amber-300 border-amber-500/40 bg-amber-500/10",
};
const BASIS_LABEL: Record<string, string> = {
  verified_past_resolution: "Backed by a verified past resolution",
  inferred: "Inferred — not yet verified",
  insufficient_evidence: "Insufficient evidence",
};

function Section({ icon: Icon, title, children }: { icon: typeof FileSearch; title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Icon className="size-4 text-cyan-400" /> {title}
      </h3>
      {children}
    </section>
  );
}

export default function InvestigationView({ inv, showMemories = true }: { inv: InvestigationOut; showMemories?: boolean }) {
  const r = inv.result;
  const cited = new Set(r.related_incidents.flatMap((x) => x.memory_ids));
  return (
    <div className="space-y-5" data-testid={`investigation-${inv.id}`}>
      <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono text-muted-foreground">
        <span className={cn("rounded border px-2 py-0.5", inv.mode === "memory" ? "border-cyan-500/40 text-cyan-300" : "border-slate-500/40 text-slate-300")} data-testid="investigation-mode">
          {inv.mode === "memory" ? "MEMORY-INFORMED" : "BASELINE · NO MEMORY"}
        </span>
        <span>{inv.model}</span>
        <span>{(inv.latency_ms / 1000).toFixed(1)}s</span>
        <span>{fmtDate(inv.created_at)}</span>
        <span>{inv.memories_used.length} memories recalled</span>
        {inv.tool_calls.length > 0 && <span>{inv.tool_calls.length} tool calls</span>}
      </div>

      <div className="grid sm:grid-cols-[1fr_auto] gap-4 items-start">
        <p className="text-base leading-relaxed text-slate-100" data-testid="investigation-summary">{r.summary}</p>
        <div className="rounded-lg border border-border bg-black/30 px-4 py-3 text-center min-w-32" data-testid="investigation-confidence">
          <p className="font-mono text-[10px] tracking-[0.2em] text-muted-foreground">CONFIDENCE</p>
          <p className="text-3xl font-heading font-semibold text-violet-300">{r.confidence_percent}%</p>
        </div>
      </div>
      <p className="font-mono text-xs text-slate-400 break-all">signature: {r.error_signature}</p>

      <Section icon={GitBranch} title="Possible root causes (hypotheses — not confirmed)">
        <div className="space-y-2">
          {r.possible_root_causes.map((c, i) => (
            <div key={i} className="rounded-md border border-border bg-card/60 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm text-slate-100">{c.cause}</span>
                <span className="ml-auto font-mono text-[10px] uppercase text-muted-foreground">{c.likelihood} · {c.basis.replace("_", " ")}</span>
              </div>
              {c.supporting_evidence.length > 0 && (
                <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">{c.supporting_evidence.map((e, j) => <li key={j}>{e}</li>)}</ul>
              )}
            </div>
          ))}
        </div>
      </Section>

      <Section icon={FileSearch} title="Supporting log evidence">
        {r.log_evidence.length === 0 ? (
          <p className="text-xs text-muted-foreground">No log excerpts cited.</p>
        ) : (
          <div className="space-y-2">
            {r.log_evidence.map((e, i) => (
              <div key={i} className="rounded-md border border-border bg-[#050810] p-3" data-testid={`log-evidence-${i}`}>
                <div className="flex items-start gap-2">
                  <code className="flex-1 font-mono text-xs text-slate-200 break-all">{e.excerpt}</code>
                  {e.verified_in_input ? (
                    <span className="shrink-0 inline-flex items-center gap-1 text-[10px] font-mono text-emerald-300"><ShieldCheck className="size-3" />found in logs</span>
                  ) : (
                    <span className="shrink-0 inline-flex items-center gap-1 text-[10px] font-mono text-amber-300"><AlertTriangle className="size-3" />not verbatim</span>
                  )}
                </div>
                <p className="text-xs text-muted-foreground mt-1">{e.interpretation}</p>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section icon={GitBranch} title="Related historical incidents (from Hindsight)">
        {r.related_incidents.length === 0 ? (
          <p className="text-xs text-muted-foreground" data-testid="no-related-incidents">
            {inv.mode === "baseline" ? "Baseline mode — memory was deliberately not used." : "No related incidents found in memory."}
          </p>
        ) : (
          <div className="space-y-2">
            {r.related_incidents.map((x, i) => (
              <div key={i} className="rounded-md border border-border bg-card/60 p-3" data-testid={`related-incident-${i}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm text-violet-300">{x.incident_ref}</span>
                  <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-mono uppercase", REL_STYLE[x.relationship])}>{x.relationship.replace("_", " ")}</span>
                  <span className="ml-auto text-[10px] font-mono text-muted-foreground">{x.memory_ids.length} memory refs</span>
                </div>
                <p className="text-xs text-slate-300 mt-1">{x.explanation}</p>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section icon={Wrench} title="Recommended diagnostic steps">
        <ol className="list-decimal pl-5 space-y-1 text-sm text-slate-200">{r.diagnostic_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
      </Section>

      <Section icon={CheckCircle2} title="Suggested resolution">
        <div className="rounded-md border border-violet-500/30 bg-violet-500/5 p-3">
          <p className="text-sm text-slate-100" data-testid="suggested-resolution">{r.suggested_resolution}</p>
          <p className="mt-2 font-mono text-[11px] text-violet-300" data-testid="resolution-basis">{BASIS_LABEL[r.resolution_basis]}</p>
        </div>
      </Section>

      <div className="grid md:grid-cols-2 gap-4">
        <Section icon={CircleHelp} title="Uncertainty">
          <ul className="list-disc pl-5 text-xs text-muted-foreground space-y-1">{r.uncertainty.map((u, i) => <li key={i}>{u}</li>)}</ul>
        </Section>
        <Section icon={CircleHelp} title="Assumptions">
          <ul className="list-disc pl-5 text-xs text-muted-foreground space-y-1">{r.assumptions.map((u, i) => <li key={i}>{u}</li>)}</ul>
        </Section>
      </div>

      <Section icon={CircleHelp} title="How memory influenced this recommendation">
        <p className="text-sm text-slate-300" data-testid="memory-influence">{r.memory_influence}</p>
      </Section>

      {showMemories && inv.memories_used.length > 0 && (
        <Section icon={FileSearch} title={`Memory evidence used (${inv.memories_used.length})`}>
          <div className="space-y-2">
            {inv.memories_used.map((m) => <MemoryCard key={m.id} m={m} highlighted={cited.has(m.id)} />)}
          </div>
        </Section>
      )}
    </div>
  );
}
