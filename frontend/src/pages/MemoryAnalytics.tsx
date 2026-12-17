import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import Markdown from "react-markdown";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PageHeader } from "@/components/AppShell";
import { EmptyState, MemoryCard, OpBadge, Stat } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiGet, apiPost } from "@/lib/api";
import { persistedQuery } from "@/lib/persist";
import { useCan } from "@/lib/workspace";
import { errMsg, fmtDate } from "@/lib/format";
import type { AnalyticsOut, Memory, MemoryEventOut, MemoryStatus, RecallResponse, ReflectResponse } from "@/lib/types";
import { tooltipStyle } from "@/pages/Dashboard";

export function MemoryExplorer() {
  const qc = useQueryClient();
  const [query, setQuery] = useState("database connection timeout");
  const [rq, setRq] = useState("What recurring incident patterns do we have, and which resolutions were verified to work?");
  const [op, setOp] = useState<string>("");
  const status = useQuery({ queryKey: ["memory-status"], queryFn: () => apiGet<MemoryStatus>("/memory/status") });
  const events = useQuery({ queryKey: ["memory-events", op], queryFn: () => apiGet<MemoryEventOut[]>(`/memory/events?limit=150${op ? `&operation=${op}` : ""}`) });
  const recall = useMutation({
    mutationFn: () => apiPost<RecallResponse>("/memory/recall", { query, budget: "mid" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["memory-events"] }); qc.invalidateQueries({ queryKey: ["memory-status"] }); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const reflect = useMutation({
    mutationFn: () => apiPost<ReflectResponse>("/memory/reflect", { query: rq, budget: "mid" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["memory-events"] }); qc.invalidateQueries({ queryKey: ["memory-status"] }); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const { can } = useCan();
  const retained = (events.data ?? []).filter((e) => e.operation === "retain" && e.status === "success");
  const s = status.data;
  return (
    <div data-testid="memory-explorer-root">
      <PageHeader kicker="Hindsight memory" title="Memory Explorer" testId="memory-title">
        <span className={`font-mono text-xs ${s?.reachable ? "text-emerald-300" : "text-red-300"}`} data-testid="memory-connection-status">
          {status.isLoading ? "checking…" : s?.reachable ? `● bank ${s.bank_id} reachable` : `● Hindsight unavailable${s?.error ? `: ${s.error}` : ""}`}
        </span>
      </PageHeader>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        <Stat label="Retained documents" value={s?.retained_documents ?? "—"} accent="text-emerald-300" testId="memory-stat-retained" />
        <Stat label="Recalls" value={s?.recalls ?? "—"} accent="text-cyan-300" testId="memory-stat-recalls" />
        <Stat label="Reflections" value={s?.reflections ?? "—"} accent="text-amber-300" testId="memory-stat-reflections" />
        <Stat label="Failed memory calls" value={s?.errors ?? "—"} accent="text-red-300" testId="memory-stat-errors" />
      </div>
      <Tabs defaultValue="recall">
        <TabsList>
          <TabsTrigger value="recall" data-testid="memory-tab-recall">Recall</TabsTrigger>
          <TabsTrigger value="reflect" data-testid="memory-tab-reflect">Reflect</TabsTrigger>
          <TabsTrigger value="retained" data-testid="memory-tab-retained">Retained knowledge</TabsTrigger>
          <TabsTrigger value="activity" data-testid="memory-tab-activity">Activity log</TabsTrigger>
        </TabsList>
        <TabsContent value="recall" className="mt-4 space-y-3">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); recall.mutate(); }}>
            <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search memories by error signature, symptom, service…" data-testid="memory-search-input" />
            <Button type="submit" disabled={recall.isPending || query.trim().length < 2} data-testid="memory-search-btn">{recall.isPending ? "Recalling…" : "Recall"}</Button>
          </form>
          <p className="text-[11px] text-muted-foreground">Live Hindsight recall (semantic + keyword + graph + temporal), filtered to the active workspace only (your private memory, or the selected team’s shared memory). Expand “Why recalled” for the retrieval scores.</p>
          {recall.data && (recall.data.results.length === 0 ? <EmptyState title="No memories matched" testId="memory-recall-empty" /> : (
            <div className="grid md:grid-cols-2 gap-3" data-testid="memory-recall-results">{recall.data.results.map((m) => <MemoryCard key={m.id} m={m} />)}</div>
          ))}
        </TabsContent>
        <TabsContent value="reflect" className="mt-4 space-y-3">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); reflect.mutate(); }}>
            <Input value={rq} onChange={(e) => setRq(e.target.value)} data-testid="memory-reflect-input" />
            <Button type="submit" disabled={!can("ai:use") || reflect.isPending || rq.trim().length < 2} className="bg-amber-600 hover:bg-amber-500" data-testid="memory-reflect-btn">{reflect.isPending ? "Reflecting…" : "Reflect"}</Button>
          </form>
          {!can("ai:use") && <p className="text-[11px] text-muted-foreground" data-testid="memory-reflect-viewer-note">Viewers can recall team memory but cannot run AI reflection.</p>}
          {reflect.data && (
            <div className="rounded-lg border border-amber-500/30 bg-card/80 p-4 space-y-3" data-testid="memory-reflect-result">
              <div className="prose prose-invert prose-sm max-w-none text-sm text-slate-200"><Markdown>{reflect.data.text}</Markdown></div>
              <p className="font-mono text-[10px] tracking-[0.2em] text-amber-300">BASED ON {reflect.data.based_on.length} MEMORIES</p>
              <div className="grid md:grid-cols-2 gap-2">{reflect.data.based_on.map((m: Memory) => <MemoryCard key={m.id} m={m} />)}</div>
            </div>
          )}
        </TabsContent>
        <TabsContent value="retained" className="mt-4 space-y-2">
          {retained.length === 0 ? <EmptyState title="Nothing retained yet" hint="Investigations and resolution outcomes are retained automatically." testId="memory-retained-empty" /> : retained.map((e) => (
            <div key={e.id} className="rounded-lg border border-border bg-card/80 p-3" data-testid={`retained-${e.id}`}>
              <div className="flex flex-wrap items-center gap-2 text-xs"><OpBadge op="retain" /><span className="font-mono text-violet-300">{String((e.detail.metadata as Record<string, string> | undefined)?.incident_ref ?? "")}</span><span className="text-muted-foreground">{e.query}</span><span className="ml-auto font-mono text-[10px] text-muted-foreground">{fmtDate(e.created_at)}</span></div>
              <pre className="mt-2 whitespace-pre-wrap font-mono text-[11px] text-slate-300 max-h-48 overflow-y-auto">{String(e.detail.content_preview ?? "")}</pre>
            </div>
          ))}
        </TabsContent>
        <TabsContent value="activity" className="mt-4">
          <div className="flex gap-2 mb-3">
            {["", "retain", "recall", "reflect", "delete"].map((o) => <Button key={o || "all"} size="xs" variant={op === o ? "default" : "outline"} onClick={() => setOp(o)} data-testid={`memory-filter-${o || "all"}`}>{o || "all"}</Button>)}
          </div>
          <div className="rounded-lg border border-border bg-card/80 divide-y divide-border">
            {(events.data ?? []).map((e) => (
              <div key={e.id} className="flex flex-wrap items-center gap-3 px-3 py-2 text-xs" data-testid={`memory-event-${e.id}`}>
                <OpBadge op={e.operation} />
                <span className={e.status === "error" ? "text-red-300" : "text-slate-300"}>{e.status}</span>
                <span className="flex-1 min-w-48 truncate text-slate-300">{e.query || e.document_id}</span>
                <span className="font-mono text-muted-foreground">{String(e.detail.purpose ?? "")}</span>
                <span className="font-mono text-muted-foreground">{e.result_count} · {e.latency_ms}ms</span>
                <span className="font-mono text-[10px] text-muted-foreground w-28 text-right">{fmtDate(e.created_at)}</span>
                {e.error && <span className="w-full text-red-300">{e.error}</span>}
              </div>
            ))}
            {events.data?.length === 0 && <p className="p-4 text-xs text-muted-foreground">No memory activity yet.</p>}
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}

const PIE = ["#EF4444", "#F97316", "#EAB308", "#38BDF8"];

export function AnalyticsPage() {
  const a = useQuery(persistedQuery<AnalyticsOut>(["analytics"], "/analytics"));
  const d = a.isError ? undefined : a.data;
  const card = "rounded-lg border border-border bg-card/80 p-4";
  return (
    <div data-testid="analytics-page-root">
      <PageHeader kicker="Database-derived metrics" title="Analytics" testId="analytics-title" />
      {a.isError && <EmptyState title="Analytics unavailable" hint={errMsg(a.error)} />}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Stat label="Total" value={d?.total ?? "—"} accent="text-slate-100" testId="analytics-total" />
        <Stat label="Active" value={d?.active ?? "—"} accent="text-cyan-300" testId="analytics-active" />
        <Stat label="Resolved" value={d?.resolved ?? "—"} accent="text-emerald-300" testId="analytics-resolved" />
        <Stat label="Critical" value={d?.critical ?? "—"} accent="text-red-300" testId="analytics-critical" />
        <Stat label="Recurring" value={d?.recurring ?? "—"} accent="text-violet-300" testId="analytics-recurring" sub="memory-matched to a past incident" />
      </div>
      <div className="grid lg:grid-cols-2 gap-4 mt-4">
        <div className={card} data-testid="analytics-learning-chart">
          <p className="text-sm font-semibold">Learning: baseline vs memory-informed investigations</p>
          <div className="h-60 mt-2"><ResponsiveContainer><BarChart data={d?.modes ?? []}>
            <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" /><XAxis dataKey="mode" tick={{ fill: "#8A96B0", fontSize: 11 }} /><YAxis tick={{ fill: "#8A96B0", fontSize: 10 }} />
            <Tooltip contentStyle={tooltipStyle} /><Legend wrapperStyle={{ fontSize: 11 }} />
            <Bar dataKey="avg_confidence" name="avg confidence %" fill="#8B5CF6" /><Bar dataKey="avg_memories" name="avg memories used" fill="#22D3EE" /><Bar dataKey="verified_basis" name="backed by verified fix" fill="#10B981" />
          </BarChart></ResponsiveContainer></div>
        </div>
        <div className={card} data-testid="analytics-severity-chart">
          <p className="text-sm font-semibold">Severity distribution</p>
          <div className="h-60 mt-2"><ResponsiveContainer><PieChart>
            <Pie data={d?.by_severity ?? []} dataKey="count" nameKey="key" innerRadius={50} outerRadius={85} paddingAngle={3}>
              {(d?.by_severity ?? []).map((s) => <Cell key={s.key} fill={PIE[["critical", "high", "medium", "low"].indexOf(s.key)] ?? "#8B5CF6"} />)}
            </Pie><Tooltip contentStyle={tooltipStyle} /><Legend wrapperStyle={{ fontSize: 11 }} />
          </PieChart></ResponsiveContainer></div>
        </div>
        <div className={card} data-testid="analytics-service-chart">
          <p className="text-sm font-semibold">Incidents by service</p>
          <div className="h-60 mt-2"><ResponsiveContainer><BarChart data={d?.by_service ?? []} layout="vertical">
            <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" /><XAxis type="number" allowDecimals={false} tick={{ fill: "#8A96B0", fontSize: 10 }} /><YAxis type="category" dataKey="key" width={130} tick={{ fill: "#8A96B0", fontSize: 10 }} />
            <Tooltip contentStyle={tooltipStyle} /><Bar dataKey="count" fill="#22D3EE" />
          </BarChart></ResponsiveContainer></div>
        </div>
        <div className={card} data-testid="analytics-outcome-chart">
          <p className="text-sm font-semibold">Resolution outcomes</p>
          <div className="h-60 mt-2"><ResponsiveContainer><BarChart data={d?.outcomes ?? []}>
            <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" /><XAxis dataKey="key" tick={{ fill: "#8A96B0", fontSize: 10 }} /><YAxis allowDecimals={false} tick={{ fill: "#8A96B0", fontSize: 10 }} />
            <Tooltip contentStyle={tooltipStyle} /><Bar dataKey="count" fill="#10B981" />
          </BarChart></ResponsiveContainer></div>
        </div>
        <div className={`${card} lg:col-span-2`} data-testid="analytics-trend-chart">
          <p className="text-sm font-semibold">Incident trend (30 days)</p>
          <div className="h-56 mt-2"><ResponsiveContainer><BarChart data={d?.trend ?? []}>
            <CartesianGrid stroke="#1E2A45" strokeDasharray="3 3" /><XAxis dataKey="date" tickFormatter={(x: string) => x.slice(5)} tick={{ fill: "#8A96B0", fontSize: 10 }} /><YAxis allowDecimals={false} tick={{ fill: "#8A96B0", fontSize: 10 }} />
            <Tooltip contentStyle={tooltipStyle} /><Legend wrapperStyle={{ fontSize: 11 }} /><Bar dataKey="created" fill="#8B5CF6" /><Bar dataKey="resolved" fill="#10B981" />
          </BarChart></ResponsiveContainer></div>
        </div>
        <div className={card} data-testid="analytics-patterns">
          <p className="text-sm font-semibold mb-2">Recurring error signatures</p>
          {(d?.recurring_signatures ?? []).length === 0 ? <p className="text-xs text-muted-foreground">No signature has repeated yet.</p> : d?.recurring_signatures.map((r) => (
            <div key={r.key} className="flex items-center gap-2 py-1 text-xs"><code className="flex-1 truncate font-mono text-slate-300">{r.key}</code><span className="font-mono text-violet-300">×{r.count}</span></div>
          ))}
        </div>
        <div className={card} data-testid="analytics-memory-ops">
          <p className="text-sm font-semibold mb-2">Hindsight operations</p>
          {(d?.memory_ops ?? []).map((r) => <div key={r.key} className="flex items-center gap-2 py-1 text-xs"><span className="flex-1 font-mono text-slate-300">{r.key}</span><span className="font-mono text-cyan-300">{r.count}</span></div>)}
          <p className="text-[11px] text-muted-foreground mt-2">Average recall latency: {d?.avg_recall_latency_ms ?? 0}ms</p>
        </div>
      </div>
    </div>
  );
}
