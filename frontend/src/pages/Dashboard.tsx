import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "@/components/AppShell";
import { EmptyState, OpBadge, SeverityBadge, Stat, StatusBadge } from "@/components/bits";
import { buttonVariants } from "@/components/ui/button";
import { persistedQuery } from "@/lib/persist";
import { useCan, useCurrentWorkspace } from "@/lib/workspace";
import { fmtDate, incRef } from "@/lib/format";
import type { AnalyticsOut, IncidentList, MemoryEventOut, MemoryStatus } from "@/lib/types";

export const tooltipStyle = { background: "#0E1424", border: "1px solid #1E2A45", borderRadius: 8, fontSize: 12 };

export default function Dashboard() {
  // persisted: the last numbers render instantly, then refresh from the database in the background
  const a = useQuery(persistedQuery<AnalyticsOut>(["analytics"], "/analytics"));
  const inc = useQuery(persistedQuery<IncidentList>(["incidents", "recent"], "/incidents?limit=6"));
  const ev = useQuery(persistedQuery<MemoryEventOut[]>(["memory-events", "recent"], "/memory/events?limit=8"));
  const ms = useQuery(persistedQuery<MemoryStatus>(["memory-status"], "/memory/status"));
  const cur = useCurrentWorkspace();
  const { can } = useCan();
  const d = a.isError ? undefined : a.data;
  const mem = d?.modes.find((m) => m.mode === "memory");
  return (
    <div data-testid="dashboard-page-root">
      <PageHeader kicker={cur.data?.team_name ? `Team · ${cur.data.team_name}` : "Command overview · personal"} title="Incident intelligence" testId="dashboard-title">
        {d && (
          <span className="text-[11px] font-mono text-muted-foreground" data-testid="dashboard-freshness">
            {a.isFetching ? "refreshing…" : `live · ${fmtDate(d.computed_at)}`}
          </span>
        )}
        <Link to="/demo" className={buttonVariants({ variant: "outline", size: "sm" })} data-testid="dashboard-demo-link">Guided demo</Link>
        {can("incident:write") && <Link to="/incidents/new" className={buttonVariants({ size: "sm" })} data-testid="dashboard-new-incident-link">New incident</Link>}
      </PageHeader>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Stat label="Total incidents" value={d?.total ?? "—"} accent="text-slate-100" testId="metric-total" />
        <Stat label="Active" value={d?.active ?? "—"} accent="text-cyan-300" testId="metric-active" />
        <Stat label="Resolved" value={d?.resolved ?? "—"} accent="text-emerald-300" testId="metric-resolved" />
        <Stat label="Critical" value={d?.critical ?? "—"} accent="text-red-300" testId="metric-critical" />
        <Stat label="Recurring (memory match)" value={d?.recurring ?? "—"} accent="text-violet-300" testId="metric-recurring" />
      </div>
      <div className="grid lg:grid-cols-3 gap-4 mt-4">
        <div className="lg:col-span-2 rounded-lg border border-border bg-card/80 p-4" data-testid="dashboard-trend-chart">
          <p className="text-sm font-semibold mb-3">Incidents created vs verified resolutions (30 days)</p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={d?.trend ?? []}>
                <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" />
                <XAxis dataKey="date" tick={{ fill: "#8A96B0", fontSize: 10 }} tickFormatter={(x: string) => x.slice(5)} />
                <YAxis allowDecimals={false} tick={{ fill: "#8A96B0", fontSize: 10 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Area type="monotone" dataKey="created" stroke="#8B5CF6" fill="#8B5CF633" />
                <Area type="monotone" dataKey="resolved" stroke="#10B981" fill="#10B98133" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="rounded-lg border border-border bg-card/80 p-4" data-testid="dashboard-memory-panel">
          <div className="flex items-center justify-between mb-3">
            <p className="text-sm font-semibold">Hindsight memory</p>
            <span className={`text-[10px] font-mono ${ms.data?.reachable ? "text-emerald-300" : "text-red-300"}`} data-testid="hindsight-status">
              {ms.isLoading ? "checking…" : ms.data?.reachable ? "● connected" : "● unavailable"}
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center mb-3">
            <div><p className="text-xl font-heading text-emerald-300">{ms.data?.retained_documents ?? "—"}</p><p className="text-[10px] text-muted-foreground font-mono">RETAINED</p></div>
            <div><p className="text-xl font-heading text-cyan-300">{ms.data?.recalls ?? "—"}</p><p className="text-[10px] text-muted-foreground font-mono">RECALLS</p></div>
            <div><p className="text-xl font-heading text-amber-300">{ms.data?.reflections ?? "—"}</p><p className="text-[10px] text-muted-foreground font-mono">REFLECTS</p></div>
          </div>
          {mem && mem.investigations > 0 && <p className="text-[11px] text-muted-foreground mb-2">Memory-informed investigations use {mem.avg_memories} memories on average.</p>}
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {(ev.data ?? []).map((e) => (
              <div key={e.id} className="flex items-center gap-2 text-xs">
                <OpBadge op={e.operation} />
                <span className="truncate text-slate-300 flex-1">{e.query || e.document_id}</span>
                <span className="font-mono text-[10px] text-muted-foreground">{e.status === "error" ? "error" : `${e.result_count}`}</span>
              </div>
            ))}
            {ev.data?.length === 0 && <p className="text-xs text-muted-foreground">No memory activity yet.</p>}
          </div>
        </div>
      </div>
      <div className="mt-4 rounded-lg border border-border bg-card/80 p-4">
        <div className="flex items-center justify-between mb-3">
          <p className="text-sm font-semibold">Recent incidents</p>
          <Link to="/incidents" className="text-xs text-cyan-300 hover:underline" data-testid="dashboard-all-incidents-link">View all</Link>
        </div>
        {inc.data?.items.length === 0 ? (
          <EmptyState title="No incidents yet" hint="Report one, or load the guided demo scenarios." testId="dashboard-empty" />
        ) : (
          <div className="divide-y divide-border">
            {(inc.data?.items ?? []).map((i) => (
              <Link key={i.id} to={`/incidents/${i.id}`} className="flex flex-wrap items-center gap-3 py-2.5 hover:bg-accent/40 px-2 rounded transition-colors" data-testid={`dashboard-incident-${i.id}`}>
                <span className="font-mono text-xs text-violet-300 w-20">{incRef(i.ref)}</span>
                <span className="text-sm flex-1 min-w-48 truncate">{i.title}</span>
                <span className="font-mono text-xs text-muted-foreground">{i.service}</span>
                <SeverityBadge s={i.severity} />
                <StatusBadge s={i.status} />
                <span className="text-[11px] text-muted-foreground w-28 text-right">{fmtDate(i.created_at)}</span>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
