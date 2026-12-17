import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, Circle, Loader2 } from "lucide-react";
import { PageHeader } from "@/components/AppShell";
import InvestigationView from "@/components/InvestigationView";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useCan, useWorkspaceId } from "@/lib/workspace";
import { apiGet, apiPatch, apiPost } from "@/lib/api";
import { endSession } from "@/lib/session";
import { errMsg, fmtDate, incRef } from "@/lib/format";
import type { ActivityOut, DemoState, IncidentOut, InvestigateResponse, ResolutionResponse, SystemStatus, UserOut, UserUpdate } from "@/lib/types";
import { cn } from "@/lib/utils";

const A = "walk-1-db-timeout", B = "walk-2-db-timeout-recurring", C = "walk-3-db-different";

export function DemoPage() {
  const qc = useQueryClient();
  const { can } = useCan();
  const ws = useWorkspaceId();
  const st = useQuery({ queryKey: ["demo-state"], queryFn: () => apiGet<DemoState>("/demo/state") });
  const inc = (k: string) => st.data?.incidents.find((i) => i.demo_key === k);
  const invOf = (i: IncidentOut | undefined, mode: string) => (i ? [...(st.data?.investigations ?? [])].reverse().find((v) => v.incident_id === i.id && v.mode === mode) : undefined);
  const verified = (i: IncidentOut | undefined) => !!i && (st.data?.resolutions ?? []).some((r) => r.incident_id === i.id && r.outcome === "verified_success" && r.retained);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["demo-state"] }); qc.invalidateQueries({ queryKey: ["incidents"] }); qc.invalidateQueries({ queryKey: ["analytics"] }); qc.invalidateQueries({ queryKey: ["memory-events"] }); };
  const run = useMutation({
    mutationFn: async (step: string) => {
      if (step.startsWith("create:")) return apiPost<IncidentOut>(`/demo/scenarios/${step.slice(7)}`);
      if (step.startsWith("inv:")) { const [, key, mode] = step.split(":"); return apiPost<InvestigateResponse>(`/incidents/${inc(key)!.id}/investigate`, { mode }); }
      if (step === "resolve") {
        const a = inc(A)!;
        return apiPost<ResolutionResponse>(`/incidents/${a.id}/resolutions`, {
          action: "Raised pgbouncer default_pool_size from 20 to 60 on orders-db and lowered checkout-api SQLAlchemy pool_size to 5 per pod so autoscaled replicas fit within the server pool.",
          outcome: "verified_success", root_cause: "Autoscaled checkout-api replicas exhausted the pgbouncer server pool (sv_active=20), so clients waited until the 30s QueuePool timeout.",
          notes: "Error rate returned to 0 within 2 minutes. Next time check pgbouncer cl_waiting before scaling pods.", investigation_id: invOf(a, "memory")?.id ?? null });
      }
      if (step === "reset") return apiPost<{ deleted: number }>("/demo/reset");
      if (step === "seed") return apiPost<IncidentOut[]>("/demo/seed");
      return null;
    },
    onSuccess: (_r, step) => { toast.success(step === "reset" ? "Demo data and its memories deleted" : "Step complete"); refresh(); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const a = inc(A), b = inc(B), c = inc(C);
  const steps = [
    { t: "1. First incident", d: "Create a database connection-timeout incident on checkout-api.", done: !!a, act: () => run.mutate(`create:${A}`) },
    { t: "2. AI investigation", d: "Memory is empty for this pattern, so the agent can only infer.", done: !!invOf(a, "memory"), act: () => run.mutate(`inv:${A}:memory`), need: !!a },
    { t: "3–4. Engineer-confirmed resolution → Hindsight retain", d: "Record the verified fix. It is retained in Hindsight as confirmed knowledge.", done: verified(a), act: () => run.mutate("resolve"), need: !!invOf(a, "memory") },
    { t: "5–6. Separate session, similar incident", d: "A new incident on a different service with the same signature. No in-process state is shared — memory comes only from Hindsight. (For a full separate session, sign out and back in first.)", done: !!b, act: () => run.mutate(`create:${B}`), need: verified(a) },
    { t: "7a. Baseline — agent without memory", d: "Investigate without Hindsight for comparison.", done: !!invOf(b, "baseline"), act: () => run.mutate(`inv:${B}:baseline`), need: !!b },
    { t: "7b–8. Hindsight recall → memory-informed recommendation", d: "Same incident, now with recall and agent tool calls.", done: !!invOf(b, "memory"), act: () => run.mutate(`inv:${B}:memory`), need: !!invOf(b, "baseline") },
    { t: "9. Different database problem", d: "Replication lag — the agent must distinguish it from the pool-exhaustion fix.", done: !!invOf(c, "memory"), act: async () => { if (!c) await run.mutateAsync(`create:${C}`); run.mutate(`inv:${C}:memory`); }, need: !!invOf(b, "memory") },
  ];
  const active = steps.findIndex((s) => !s.done);
  const bBase = invOf(b, "baseline"), bMem = invOf(b, "memory"), cMem = invOf(c, "memory");
  return (
    <div data-testid="demo-walkthrough-root">
      <PageHeader kicker="Judge walkthrough · live services" title="Guided demo: watch RECALLX learn" testId="demo-title">
        <Button variant="outline" size="sm" disabled={run.isPending || !can("demo:run")} onClick={() => run.mutate("seed")} data-testid="demo-seed-btn">Load sample org incidents</Button>
        <Button variant="destructive" size="sm" disabled={run.isPending || !can("demo:run") || (ws !== "personal" && !can("incident:delete_any"))} onClick={() => run.mutate("reset")} data-testid="demo-reset-btn">Reset demo</Button>
      </PageHeader>
      <p className="text-sm text-muted-foreground max-w-3xl mb-5">Fictional organisation <b className="text-slate-200">Northwind Pay</b>. Every record is labelled demonstration data, stored in PostgreSQL and processed by the same live Groq + Hindsight logic as any other incident.</p>
      <div className="grid xl:grid-cols-[380px_1fr] gap-5">
        <ol className="space-y-2">
          {steps.map((s, i) => (
            <li key={s.t} className={cn("rounded-lg border p-3 transition-colors", i === active ? "border-violet-500/50 bg-violet-500/5" : "border-border bg-card/70")} data-testid={`demo-step-${i}`}>
              <div className="flex items-start gap-2">
                {s.done ? <CheckCircle2 className="size-4 text-emerald-400 mt-0.5" /> : run.isPending && i === active ? <Loader2 className="size-4 animate-spin text-cyan-300 mt-0.5" /> : <Circle className="size-4 text-muted-foreground mt-0.5" />}
                <div className="flex-1">
                  <p className="text-sm font-medium">{s.t}</p>
                  <p className="text-xs text-muted-foreground mt-0.5">{s.d}</p>
                  {i === active && <Button size="sm" className="mt-2" disabled={run.isPending || s.need === false || !can("demo:run")} onClick={s.act} data-testid={`demo-step-${i}-run`}>{run.isPending ? "Running live…" : "Run step"}</Button>}
                </div>
              </div>
            </li>
          ))}
          {active === -1 && <p className="text-sm text-emerald-300" data-testid="demo-complete">Walkthrough complete — RECALLX learned from INC-{a?.ref}.</p>}
        </ol>
        <div className="space-y-4 min-w-0">
          {!bMem && !invOf(a, "memory") && <div className="rounded-lg border border-dashed border-border p-8 text-sm text-muted-foreground">Results of each live step appear here.</div>}
          {invOf(a, "memory") && !bMem && <div className="rounded-lg border border-border bg-card/80 p-4"><p className="font-mono text-xs text-violet-300 mb-3">{incRef(a!.ref)} — first investigation</p><InvestigationView inv={invOf(a, "memory")!} showMemories={false} /></div>}
          {bBase && bMem && (
            <div data-testid="demo-learning-evidence">
              <p className="text-sm font-semibold mb-2">Visible evidence of learning — {incRef(b!.ref)}</p>
              <div className="grid lg:grid-cols-2 gap-4">
                <div className="rounded-lg border border-border bg-card/80 p-4"><InvestigationView inv={bBase} showMemories={false} /></div>
                <div className="rounded-lg border border-cyan-500/40 bg-card/80 p-4"><InvestigationView inv={bMem} /></div>
              </div>
            </div>
          )}
          {cMem && <div className="rounded-lg border border-amber-500/30 bg-card/80 p-4" data-testid="demo-distinction"><p className="font-mono text-xs text-amber-300 mb-3">{incRef(c!.ref)} — different database failure</p><InvestigationView inv={cMem} /></div>}
          {(a || b || c) && <div className="flex gap-3 text-xs">{[a, b, c].filter(Boolean).map((i) => <Link key={i!.id} to={`/incidents/${i!.id}`} className="text-cyan-300 hover:underline">{incRef(i!.ref)} detail →</Link>)}</div>}
        </div>
      </div>
    </div>
  );
}

export function SettingsPage() {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => apiGet<UserOut>("/me") });
  const sys = useQuery({ queryKey: ["system-status"], queryFn: () => apiGet<SystemStatus>("/system/status") });
  const save = useMutation({
    mutationFn: (b: UserUpdate) => apiPatch<UserOut>("/me", b),
    onSuccess: () => { toast.success("Settings saved"); qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => toast.error(errMsg(e)),
  });
  const row = (name: string, s: SystemStatus["database"] | undefined, id: string) => (
    <div className="flex items-start gap-3 py-2" data-testid={id}>
      <span className={cn("mt-1 size-2.5 rounded-full", !s ? "bg-slate-500" : s.ok ? "bg-emerald-400" : "bg-red-400")} />
      <div className="flex-1"><p className="text-sm">{name}</p><p className="font-mono text-[11px] text-muted-foreground break-all">{s ? JSON.stringify(s.detail) : "checking…"}</p></div>
    </div>
  );
  return (
    <div className="max-w-3xl space-y-5" data-testid="settings-page-root">
      <PageHeader kicker="Configuration" title="Settings" testId="settings-title">
        <Button variant="outline" size="sm" onClick={() => sys.refetch()} data-testid="settings-recheck-btn">Re-check services</Button>
      </PageHeader>
      <div className="rounded-lg border border-border bg-card/80 p-4">
        <p className="text-sm font-semibold mb-1">Integration status (live)</p>
        {row("PostgreSQL (Alembic migrations)", sys.data?.database, "status-database")}
        {row("Groq inference", sys.data?.groq, "status-groq")}
        {row("Hindsight Cloud memory", sys.data?.hindsight, "status-hindsight")}
        <p className="text-[11px] text-muted-foreground mt-2">API keys are stored as server-side secrets and are never sent to the browser.</p>
      </div>
      <div className="rounded-lg border border-border bg-card/80 p-4 space-y-4">
        <p className="text-sm font-semibold">Memory behaviour</p>
        <div className="flex items-center justify-between gap-4">
          <div><Label>Recall depth</Label><p className="text-[11px] text-muted-foreground">Hindsight recall budget used in investigations.</p></div>
          <div className="flex gap-1">{(["low", "mid", "high"] as const).map((b) => <Button key={b} size="xs" variant={me.data?.recall_budget === b ? "default" : "outline"} onClick={() => save.mutate({ recall_budget: b })} data-testid={`settings-budget-${b}`}>{b}</Button>)}</div>
        </div>
        <div className="flex items-center justify-between gap-4">
          <div><Label>Retain incident reports</Label><p className="text-[11px] text-muted-foreground">Retain each investigated incident (marked unverified) so later incidents can recall it.</p></div>
          <Switch checked={!!me.data?.auto_retain_reports} onCheckedChange={(v: boolean) => save.mutate({ auto_retain_reports: v })} data-testid="settings-auto-retain-switch" />
        </div>
      </div>
    </div>
  );
}

export function ProfilePage() {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => apiGet<UserOut>("/me") });
  const act = useQuery({ queryKey: ["activity"], queryFn: () => apiGet<ActivityOut>("/me/activity") });
  const [form, setForm] = useState<UserUpdate | null>(null);
  const v = form ?? { display_name: me.data?.display_name ?? "", team: me.data?.team ?? "", role_title: me.data?.role_title ?? "" };
  const save = useMutation({
    mutationFn: (b: UserUpdate) => apiPatch<UserOut>("/me", b),
    onSuccess: () => { toast.success("Profile saved"); setForm(null); qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <div className="max-w-3xl space-y-5" data-testid="profile-page-root">
      <PageHeader kicker="Account" title="Profile" testId="profile-title">
        <Button variant="outline" size="sm" onClick={() => endSession("/")} data-testid="logout-btn">Log out</Button>
      </PageHeader>
      <div className="rounded-lg border border-border bg-card/80 p-4 space-y-4">
        <p className="font-mono text-xs text-muted-foreground" data-testid="profile-email">{me.data?.email ?? "…"} · member since {fmtDate(me.data?.created_at, false)}</p>
        <div className="grid sm:grid-cols-3 gap-3">
          <div className="space-y-1.5"><Label htmlFor="dn">Display name</Label><Input id="dn" value={v.display_name ?? ""} onChange={(e) => setForm({ ...v, display_name: e.target.value })} data-testid="profile-name-input" /></div>
          <div className="space-y-1.5"><Label htmlFor="tm">Team</Label><Input id="tm" value={v.team ?? ""} onChange={(e) => setForm({ ...v, team: e.target.value })} data-testid="profile-team-input" /></div>
          <div className="space-y-1.5"><Label htmlFor="rt">Role</Label><Input id="rt" value={v.role_title ?? ""} onChange={(e) => setForm({ ...v, role_title: e.target.value })} data-testid="profile-role-input" /></div>
        </div>
        <Button disabled={!form || save.isPending || !v.display_name?.trim()} onClick={() => save.mutate(v)} data-testid="profile-save-btn">{save.isPending ? "Saving…" : "Save profile"}</Button>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3" data-testid="profile-activity">
        {act.data && Object.entries(act.data).map(([k, n]) => (
          <div key={k} className="rounded-lg border border-border bg-card/80 p-3"><p className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{k.replace("_", " ")}</p><p className="text-2xl font-heading mt-1">{n}</p></div>
        ))}
      </div>
    </div>
  );
}
