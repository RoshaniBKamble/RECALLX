import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { PageHeader } from "@/components/AppShell";
import { EmptyState, OutcomeBadge, SeverityBadge, StatusBadge } from "@/components/bits";
import IncidentForm from "@/components/IncidentForm";
import InvestigationView from "@/components/InvestigationView";
import ResolutionDialog from "@/components/ResolutionDialog";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiDelete, apiGet, apiPatch, apiPost } from "@/lib/api";
import { STATUSES, errMsg, fmtDate, incRef } from "@/lib/format";
import type { IncidentDetail, IncidentOut, IncidentUpdate, ResolutionResponse, Status } from "@/lib/types";
import { getSessionUser, useCan } from "@/lib/workspace";
import SimilarAlert from "@/components/SimilarAlert";
import HandoffDialog from "@/components/HandoffDialog";

export default function IncidentDetailPage() {
  const { can } = useCan();
  const { id = "" } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const q = useQuery({ queryKey: ["incident", id], queryFn: () => apiGet<IncidentDetail>(`/incidents/${id}`) });
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["incident", id] });
    qc.invalidateQueries({ queryKey: ["incidents"] });
    qc.invalidateQueries({ queryKey: ["analytics"] });
  };
  const update = useMutation({
    mutationFn: (b: IncidentUpdate) => apiPatch<IncidentOut>(`/incidents/${id}`, b),
    onSuccess: () => { toast.success("Incident updated"); invalidate(); setEditOpen(false); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const del = useMutation({
    mutationFn: () => apiDelete<void>(`/incidents/${id}`),
    onSuccess: () => { toast.success("Incident and its Hindsight memories deleted"); qc.invalidateQueries({ queryKey: ["incidents"] }); nav("/incidents"); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const retry = useMutation({
    mutationFn: (rid: string) => apiPost<ResolutionResponse>(`/resolutions/${rid}/retain`),
    onSuccess: () => { toast.success("Retained in Hindsight"); invalidate(); },
    onError: (e) => toast.error(errMsg(e)),
  });

  if (q.isError) return <EmptyState title="Incident not available" hint={errMsg(q.error)} testId="incident-detail-error" />;
  if (!q.data) return <p className="text-sm text-muted-foreground font-mono" data-testid="incident-detail-loading">Loading incident…</p>;
  const { incident: inc, investigations, resolutions, timeline, related, handoffs, assignee_name } = q.data;
  const latest = investigations[0];
  const baseline = investigations.find((i) => i.mode === "baseline");
  const memory = investigations.find((i) => i.mode === "memory");
  const canWrite = can("incident:write");
  const canDelete = can("incident:delete_any") || (can("incident:delete_own") && inc.owner_id === getSessionUser());

  return (
    <div data-testid="incident-detail-root">
      <PageHeader kicker={`${incRef(inc.ref)} · ${inc.service} · ${inc.environment}`} title={inc.title} testId="incident-detail-title">
        <HandoffDialog inc={inc} />
        <Link to={`/incidents/${inc.id}/investigate`} className={buttonVariants({ size: "sm" })} data-testid="open-workspace-btn">Open AI workspace</Link>
        {canWrite && <Dialog open={editOpen} onOpenChange={setEditOpen}>
          <DialogTrigger render={<Button variant="outline" size="sm" data-testid="edit-incident-btn" />}>Edit</DialogTrigger>
          <DialogContent className="sm:max-w-3xl max-h-[90vh] overflow-y-auto">
            <DialogHeader><DialogTitle>Edit {incRef(inc.ref)}</DialogTitle></DialogHeader>
            <IncidentForm initial={inc} submitLabel="Save changes" pending={update.isPending} onSubmit={(v) => update.mutate(v)} />
          </DialogContent>
        </Dialog>}
        {canDelete && <Dialog>
          <DialogTrigger render={<Button variant="destructive" size="sm" data-testid="delete-incident-btn" />}>Delete</DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Delete {incRef(inc.ref)}?</DialogTitle>
              <DialogDescription>This permanently removes the incident, its investigations and its retained Hindsight memories.</DialogDescription>
            </DialogHeader>
            <DialogFooter><Button variant="destructive" disabled={del.isPending} onClick={() => del.mutate()} data-testid="confirm-delete-incident-btn">{del.isPending ? "Deleting…" : "Delete permanently"}</Button></DialogFooter>
          </DialogContent>
        </Dialog>}
      </PageHeader>

      <SimilarAlert inc={inc} />
      <div className="flex flex-wrap items-center gap-3 mb-5">
        {inc.team_id && (
          <span className="text-xs rounded border border-border px-2 py-1" data-testid="incident-assignee">
            Assignee: <b>{assignee_name ?? "unassigned"}</b>
          </span>
        )}
        <SeverityBadge s={inc.severity} />
        <Select value={inc.status} disabled={!canWrite} onValueChange={(v: string) => update.mutate({ status: v as Status })}>
          <SelectTrigger className="w-40" data-testid="incident-status-select"><SelectValue /></SelectTrigger>
          <SelectContent>{STATUSES.map((s) => <SelectItem key={s} value={s} data-testid={`status-option-${s}`}>{s}</SelectItem>)}</SelectContent>
        </Select>
        <StatusBadge s={inc.status} />
        {inc.is_demo && <span className="text-[10px] font-mono text-amber-300 border border-amber-500/30 rounded px-2 py-0.5">DEMONSTRATION DATA</span>}
        <span className="text-xs text-muted-foreground">Occurred {fmtDate(inc.occurred_at)}</span>
      </div>

      <div className="grid lg:grid-cols-[1fr_340px] gap-5">
        <Tabs defaultValue="overview">
          <TabsList>
            <TabsTrigger value="overview" data-testid="tab-overview">Overview</TabsTrigger>
            <TabsTrigger value="investigation" data-testid="tab-investigation">Investigation</TabsTrigger>
            <TabsTrigger value="compare" data-testid="tab-compare">Before vs after memory</TabsTrigger>
          </TabsList>
          <TabsContent value="overview" className="space-y-4 mt-4">
            <div className="rounded-lg border border-border bg-card/80 p-4 space-y-3">
              <p className="text-sm text-slate-200 whitespace-pre-wrap" data-testid="incident-description">{inc.description}</p>
              {inc.error_message && <pre className="font-mono text-xs text-red-300 bg-[#050810] rounded p-3 whitespace-pre-wrap break-all">{inc.error_message}</pre>}
              {inc.logs && <pre className="font-mono text-[11px] text-slate-300 bg-[#050810] rounded p-3 overflow-x-auto max-h-72">{inc.logs}</pre>}
              <p className="font-mono text-[11px] text-muted-foreground break-all">signature: {inc.error_signature}</p>
            </div>
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4" data-testid="root-cause-record">
              <p className="font-mono text-[10px] tracking-[0.2em] text-emerald-300">ROOT CAUSE RECORD</p>
              <p className="text-sm mt-1">{inc.root_cause ?? "Not verified yet."}</p>
              {inc.resolution_summary && <p className="text-xs text-muted-foreground mt-1">Fix: {inc.resolution_summary}</p>}
            </div>
            <div className="rounded-lg border border-border bg-card/80 p-4">
              <p className="text-sm font-semibold mb-2">Related incidents</p>
              {related.length === 0 ? <p className="text-xs text-muted-foreground">None cited by a memory-informed investigation yet.</p> : related.map((r, i) => (
                <div key={i} className="flex flex-wrap items-center gap-2 py-1.5 text-sm" data-testid={`detail-related-${i}`}>
                  {r.incident_id ? <Link to={`/incidents/${r.incident_id}`} className="font-mono text-violet-300 hover:underline">{r.ref}</Link> : <span className="font-mono text-violet-300">{r.ref}</span>}
                  <span className="text-[10px] font-mono uppercase text-cyan-300">{r.relationship.replace("_", " ")}</span>
                  <span className="text-xs text-muted-foreground flex-1">{r.title ?? "(deleted or another record)"}</span>
                </div>
              ))}
            </div>
          </TabsContent>
          <TabsContent value="investigation" className="mt-4">
            {latest ? <div className="rounded-lg border border-border bg-card/80 p-5"><InvestigationView inv={latest} /></div> : <EmptyState title="Not investigated yet" hint="Open the AI workspace to run an investigation." />}
          </TabsContent>
          <TabsContent value="compare" className="mt-4">
            {baseline && memory ? (
              <div className="grid xl:grid-cols-2 gap-4" data-testid="compare-view">
                <div className="rounded-lg border border-border bg-card/80 p-4"><InvestigationView inv={baseline} showMemories={false} /></div>
                <div className="rounded-lg border border-cyan-500/30 bg-card/80 p-4"><InvestigationView inv={memory} /></div>
              </div>
            ) : <EmptyState title="Run both a baseline and a memory-informed investigation to compare" hint="Both buttons are in the AI workspace." testId="compare-empty" />}
          </TabsContent>
        </Tabs>

        <aside className="space-y-4">
          <div className="rounded-lg border border-border bg-card/80 p-4">
            <div className="flex items-center justify-between mb-3"><p className="text-sm font-semibold">Resolution records</p></div>
            <ResolutionDialog incidentId={inc.id} suggested={latest?.result.suggested_resolution} investigationId={latest?.id} />
            <div className="mt-3 space-y-2">
              {resolutions.map((r) => (
                <div key={r.id} className="rounded-md border border-border p-2.5" data-testid={`resolution-${r.id}`}>
                  <div className="flex items-center gap-2"><OutcomeBadge o={r.outcome} />{r.retained && <span className="text-[10px] font-mono text-emerald-300">● retained</span>}</div>
                  <p className="text-xs text-slate-300 mt-1.5 line-clamp-4">{r.action}</p>
                  {r.root_cause && <p className="text-[11px] text-muted-foreground mt-1">Root cause: {r.root_cause}</p>}
                  {!r.retained && (r.outcome === "verified_success" || r.outcome === "failed") && (
                    <Button size="xs" variant="outline" className="mt-2" disabled={!can("resolution:record")} onClick={() => retry.mutate(r.id)} data-testid={`retry-retain-${r.id}`}>Retry retain</Button>
                  )}
                </div>
              ))}
            </div>
          </div>
          {handoffs.length > 0 && (
            <div className="rounded-lg border border-border bg-card/80 p-4" data-testid="incident-handoffs">
              <p className="text-sm font-semibold mb-2">Handoffs ({handoffs.length})</p>
              <div className="space-y-2">
                {handoffs.map((h) => (
                  <div key={h.id} className="text-xs border-l-2 border-cyan-500/50 pl-3" data-testid={`incident-handoff-${h.id}`}>
                    <p><b>{h.from_name}</b> → <b>{h.to_name}</b> <span className="text-muted-foreground font-mono text-[10px]">{fmtDate(h.created_at)}</span></p>
                    <p className="text-slate-300 mt-0.5 whitespace-pre-wrap">{h.note}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="rounded-lg border border-border bg-card/80 p-4" data-testid="incident-timeline">
            <p className="text-sm font-semibold mb-3">Timeline</p>
            <ol className="relative border-l border-border ml-1.5 space-y-3">
              {timeline.map((t) => (
                <li key={t.id} className="pl-4">
                  <span className="absolute -left-[5px] mt-1.5 size-2.5 rounded-full bg-violet-500" />
                  <p className="text-xs text-slate-200">{t.message}</p>
                  <p className="text-[10px] font-mono text-muted-foreground">{fmtDate(t.created_at)}</p>
                </li>
              ))}
            </ol>
          </div>
        </aside>
      </div>
    </div>
  );
}
