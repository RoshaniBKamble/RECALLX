import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { FlaskConical, Ruler } from "lucide-react";
import { PageHeader } from "@/components/AppShell";
import { EmptyState } from "@/components/bits";
import { tooltipStyle } from "@/pages/Dashboard";
import { errMsg, fmtDate } from "@/lib/format";
import { persistedQuery } from "@/lib/persist";
import type { Comparison, LearningOut } from "@/lib/types";
import { useCurrentWorkspace } from "@/lib/workspace";
import { cn } from "@/lib/utils";

export function fmtMinutes(m: number | null | undefined): string {
  if (m == null) return "—";
  if (m < 60) return `${Math.round(m)}m`;
  if (m < 60 * 48) return `${Math.floor(m / 60)}h ${Math.round(m % 60)}m`;
  return `${Math.floor(m / 1440)}d ${Math.round((m % 1440) / 60)}h`;
}

const fmtVal = (c: Comparison, v: number | null) => (v == null ? "—" : c.unit === "minutes" ? fmtMinutes(v) : c.unit === "percent" ? `${v}%` : `${v}`);

function ComparisonCard({ c }: { c: Comparison }) {
  const measured = c.status === "measured";
  const improved = measured && c.delta != null && c.delta !== 0 && (c.direction === "lower_is_better" ? c.delta < 0 : c.delta > 0);
  const worse = measured && c.delta != null && c.delta !== 0 && !improved;
  return (
    <div className={cn("rounded-lg border p-4 bg-card/80", measured ? "border-border" : "border-dashed border-slate-600")} data-testid={`learning-comparison-${c.key}`}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium leading-snug">{c.label}</p>
        <span
          className={cn("shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase", measured ? "text-emerald-300 border-emerald-500/40" : "text-slate-400 border-slate-600")}
          data-testid={`learning-comparison-status-${c.key}`}
        >
          {measured ? "measured" : "insufficient data"}
        </span>
      </div>
      {measured ? (
        <div className="mt-3 flex items-end gap-3">
          <div><p className="text-[10px] font-mono text-muted-foreground">EARLIER (n={c.n_before})</p><p className="text-xl font-heading">{fmtVal(c, c.before)}</p></div>
          <span className="pb-1 text-muted-foreground">→</span>
          <div><p className="text-[10px] font-mono text-muted-foreground">LATER (n={c.n_after})</p><p className="text-xl font-heading">{fmtVal(c, c.after)}</p></div>
          <p className={cn("ml-auto pb-1 font-mono text-sm", improved ? "text-emerald-300" : worse ? "text-red-300" : "text-muted-foreground")} data-testid={`learning-comparison-delta-${c.key}`}>
            {c.change_pct != null ? `${c.change_pct > 0 ? "+" : ""}${c.change_pct}%` : c.delta != null ? `${c.delta > 0 ? "+" : ""}${c.unit === "minutes" ? fmtMinutes(Math.abs(c.delta)) : c.delta}${c.unit === "percent" || c.unit === "points" ? " pts" : ""}` : ""}
          </p>
        </div>
      ) : (
        <p className="mt-3 text-2xl font-heading text-slate-500" data-testid={`learning-comparison-empty-${c.key}`}>—</p>
      )}
      <p className="mt-2 text-[11px] text-muted-foreground">{c.note}</p>
    </div>
  );
}

export default function LearningPage() {
  const cur = useCurrentWorkspace();
  const q = useQuery(persistedQuery<LearningOut>(["learning"], "/analytics/learning"));
  const d = q.isError ? undefined : q.data;
  const card = "rounded-lg border border-border bg-card/80 p-4";
  const invData = (d?.investigations ?? []).map((p, i) => ({
    n: i + 1, ref: p.ref, memory: p.mode === "memory" ? p.confidence : null, baseline: p.mode === "baseline" ? p.confidence : null,
    memories: p.memories_used, learned: p.learned_before,
  }));
  const ttrData = (d?.resolved ?? []).map((r) => ({ ref: r.ref, hours: Math.round((r.ttr_minutes / 60) * 10) / 10, learned: r.learned_before }));
  return (
    <div data-testid="learning-page-root">
      <PageHeader kicker={cur.data?.team_name ? `Team · ${cur.data.team_name}` : "Personal workspace"} title="Learning timeline" testId="learning-title">
        {d && <span className="text-[11px] font-mono text-muted-foreground" data-testid="learning-computed-at">computed {fmtDate(d.computed_at)}{q.isFetching ? " · refreshing…" : ""}</span>}
      </PageHeader>
      <div className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3 mb-5 text-xs text-slate-300 flex gap-2" data-testid="learning-method-note">
        <Ruler className="size-4 text-cyan-300 shrink-0 mt-0.5" />
        <span>
          Every number comes from this workspace's incident, investigation and resolution records. A change is reported only when each period
          has at least {d?.min_sample ?? 3} data points; otherwise it is labelled <b>insufficient data</b> and no percentage is shown.
          Time to fix = incident occurrence → first engineer-verified fix.{d && d.excluded_invalid > 0 ? ` ${d.excluded_invalid} incident(s) excluded because the fix was recorded before the stated occurrence time.` : ""}
        </span>
      </div>
      {q.isError && <EmptyState title="Learning timeline unavailable" hint={errMsg(q.error)} testId="learning-error" />}
      <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">
        {(d?.comparisons ?? []).map((c) => <ComparisonCard key={c.key} c={c} />)}
      </div>
      <div className="grid lg:grid-cols-2 gap-4 mt-4">
        <div className={card} data-testid="learning-ttr-chart">
          <p className="text-sm font-semibold">Time to verified fix, per resolved incident</p>
          <p className="text-[11px] text-muted-foreground mb-2">Bars: hours to fix. Line: confirmed outcomes already in memory when the incident was reported.</p>
          {ttrData.length === 0 ? (
            <EmptyState title="No verified fixes yet" hint="Confirm a fix as successful on an incident to start this chart." testId="learning-ttr-empty" />
          ) : (
            <div className="h-64"><ResponsiveContainer><ComposedChart data={ttrData}>
              <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" />
              <XAxis dataKey="ref" tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <YAxis yAxisId="h" tick={{ fill: "#8A96B0", fontSize: 10 }} unit="h" />
              <YAxis yAxisId="m" orientation="right" allowDecimals={false} tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <Tooltip contentStyle={tooltipStyle} /><Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar yAxisId="h" dataKey="hours" name="hours to verified fix" fill="#10B981" radius={[3, 3, 0, 0]} />
              <Line yAxisId="m" dataKey="learned" name="outcomes in memory" stroke="#22D3EE" strokeWidth={2} dot={{ r: 3 }} />
            </ComposedChart></ResponsiveContainer></div>
          )}
        </div>
        <div className={card} data-testid="learning-confidence-chart">
          <p className="text-sm font-semibold">Investigation confidence over time</p>
          <p className="text-[11px] text-muted-foreground mb-2">Each point is one real investigation, in order. Memory-informed vs baseline (no memory).</p>
          {invData.length === 0 ? (
            <EmptyState title="No investigations yet" hint="Run an AI investigation to start this chart." testId="learning-confidence-empty" />
          ) : (
            <div className="h-64"><ResponsiveContainer><LineChart data={invData}>
              <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" />
              <XAxis dataKey="n" tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <YAxis domain={[0, 100]} unit="%" tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <Tooltip contentStyle={tooltipStyle} labelFormatter={(n) => invData[Number(n) - 1]?.ref ?? ""} /><Legend wrapperStyle={{ fontSize: 11 }} />
              <Line dataKey="memory" name="memory-informed" stroke="#22D3EE" strokeWidth={2} connectNulls dot={{ r: 3 }} />
              <Line dataKey="baseline" name="baseline" stroke="#F59E0B" strokeWidth={2} strokeDasharray="4 3" connectNulls dot={{ r: 3 }} />
            </LineChart></ResponsiveContainer></div>
          )}
        </div>
        <div className={`${card} lg:col-span-2`} data-testid="learning-weekly-chart">
          <p className="text-sm font-semibold">Confirmed outcomes per week</p>
          <p className="text-[11px] text-muted-foreground mb-2">Successful vs failed fixes recorded by engineers; the line is the week's median time to fix.</p>
          {(d?.weeks ?? []).length === 0 ? (
            <EmptyState title="No weekly history yet" testId="learning-weekly-empty" />
          ) : (
            <div className="h-60"><ResponsiveContainer><ComposedChart data={(d?.weeks ?? []).map((w) => ({ ...w, ttr_h: w.median_ttr_minutes == null ? null : Math.round((w.median_ttr_minutes / 60) * 10) / 10 }))}>
              <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" />
              <XAxis dataKey="week" tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <YAxis yAxisId="c" allowDecimals={false} tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <YAxis yAxisId="h" orientation="right" unit="h" tick={{ fill: "#8A96B0", fontSize: 10 }} />
              <Tooltip contentStyle={tooltipStyle} /><Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar yAxisId="c" dataKey="verified_fixes" name="verified fixes" stackId="o" fill="#10B981" />
              <Bar yAxisId="c" dataKey="failed_fixes" name="failed attempts" stackId="o" fill="#EF4444" />
              <Line yAxisId="h" dataKey="ttr_h" name="median hours to fix" stroke="#F59E0B" connectNulls />
            </ComposedChart></ResponsiveContainer></div>
          )}
        </div>
      </div>
      {(d?.resolved ?? []).length > 0 && (
        <div className={`${card} mt-4 overflow-x-auto`} data-testid="learning-resolved-table">
          <p className="text-sm font-semibold mb-2 flex items-center gap-2"><FlaskConical className="size-4 text-amber-300" />Resolved incidents (source rows)</p>
          <table className="w-full text-xs">
            <thead className="text-muted-foreground font-mono text-[10px] uppercase"><tr><th className="text-left py-1">Incident</th><th className="text-left">Verified</th><th className="text-right">Time to fix</th><th className="text-right">Outcomes in memory</th><th className="text-right">Memory confidence</th><th className="text-left pl-3">Basis</th></tr></thead>
            <tbody className="divide-y divide-border">
              {d!.resolved.map((r) => (
                <tr key={r.incident_id} data-testid={`learning-resolved-row-${r.incident_id}`}>
                  <td className="py-1.5"><span className="font-mono text-violet-300">{r.ref}</span> <span className="text-slate-300">{r.title}</span></td>
                  <td>{fmtDate(r.resolved_at)}</td>
                  <td className="text-right font-mono">{fmtMinutes(r.ttr_minutes)}</td>
                  <td className="text-right font-mono">{r.learned_before}</td>
                  <td className="text-right font-mono">{r.confidence == null ? "not investigated" : `${r.confidence}%`}</td>
                  <td className="pl-3 font-mono text-muted-foreground">{r.basis ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
