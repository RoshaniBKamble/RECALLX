import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import Markdown from "react-markdown";
import { BrainCircuit, Send } from "lucide-react";
import { EmptyState, MemoryCard, SeverityBadge, StatusBadge } from "@/components/bits";
import InvestigationView from "@/components/InvestigationView";
import ResolutionDialog from "@/components/ResolutionDialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { apiGet, apiPost } from "@/lib/api";
import { errMsg, fmtDate, incRef } from "@/lib/format";
import type { ChatMessageOut, IncidentDetail, InvestigateResponse } from "@/lib/types";
import { useCan } from "@/lib/workspace";
import SimilarAlert from "@/components/SimilarAlert";

export default function Workspace() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [msg, setMsg] = useState("");
  const { can, ready } = useCan();
  const canAi = can("ai:use");
  const q = useQuery({ queryKey: ["incident", id], queryFn: () => apiGet<IncidentDetail>(`/incidents/${id}`) });
  const chat = useQuery({ queryKey: ["chat", id], queryFn: () => apiGet<ChatMessageOut[]>(`/incidents/${id}/chat`) });
  const inv = useMutation({
    mutationFn: (mode: "memory" | "baseline") => apiPost<InvestigateResponse>(`/incidents/${id}/investigate`, { mode }),
    onSuccess: (r) => {
      toast.success(`Investigation complete — ${r.investigation.memories_used.length} memories recalled`);
      if (r.retained_report) toast.success("Incident report retained in Hindsight");
      if (r.retain_error) toast.error(`Hindsight retain failed: ${r.retain_error}`);
      qc.invalidateQueries({ queryKey: ["incident", id] });
      qc.invalidateQueries({ queryKey: ["analytics"] });
      qc.invalidateQueries({ queryKey: ["memory-events"] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const ask = useMutation({
    mutationFn: (message: string) => apiPost<ChatMessageOut>(`/incidents/${id}/chat`, { message }),
    onSuccess: () => { setMsg(""); qc.invalidateQueries({ queryKey: ["chat", id] }); },
    onError: (e) => toast.error(errMsg(e)),
  });

  if (q.isError) return <EmptyState title="Incident not available" hint={errMsg(q.error)} testId="workspace-error" />;
  const d = q.data;
  const latest = d?.investigations[0];
  const lastAnswer = [...(chat.data ?? [])].reverse().find((m) => m.role === "assistant");
  const busy = inv.isPending || ask.isPending;

  return (
    <>
    {d && <SimilarAlert inc={d.incident} />}
    <div className="grid xl:grid-cols-[300px_1fr_360px] gap-5" data-testid="ai-workspace-root">
      <aside className="space-y-4">
        <div className="rounded-lg border border-border bg-card/80 p-4">
          <p className="font-mono text-[11px] text-violet-300">{d ? incRef(d.incident.ref) : "…"}</p>
          <h1 className="text-lg font-semibold tracking-tight mt-1" data-testid="workspace-incident-title">{d?.incident.title ?? "Loading…"}</h1>
          {d && (
            <div className="flex flex-wrap gap-2 mt-3"><SeverityBadge s={d.incident.severity} /><StatusBadge s={d.incident.status} /></div>
          )}
          <p className="font-mono text-xs text-muted-foreground mt-3">{d?.incident.service} · {d?.incident.environment}</p>
          {d?.incident.error_message && <pre className="mt-3 font-mono text-[11px] text-red-300 bg-[#050810] rounded p-2 whitespace-pre-wrap break-all max-h-40 overflow-y-auto">{d.incident.error_message}</pre>}
          <Link to={`/incidents/${id}`} className="mt-3 inline-block text-xs text-cyan-300 hover:underline" data-testid="workspace-detail-link">Incident detail & timeline →</Link>
        </div>
        <div className="rounded-lg border border-border bg-card/80 p-4 space-y-2">
          <p className="text-sm font-semibold">Run investigation</p>
          {ready && !canAi && <p className="text-[11px] text-amber-300" data-testid="workspace-viewer-note">Read-only: viewers can review investigations but cannot run them.</p>}
          {d?.incident.team_id && <p className="text-[11px] text-muted-foreground" data-testid="workspace-team-memory-note">Team workspace: recall uses shared team memory; only confirmed fix outcomes are retained.</p>}
          <Button className="w-full bg-violet-600 hover:bg-violet-500" disabled={busy || !d || !canAi} onClick={() => inv.mutate("memory")} data-testid="groq-investigation-trigger-btn">
            <BrainCircuit className="size-4" /> {inv.isPending && inv.variables === "memory" ? "Recalling & reasoning…" : "Investigate with memory"}
          </Button>
          <Button variant="outline" className="w-full" disabled={busy || !d || !canAi} onClick={() => inv.mutate("baseline")} data-testid="baseline-investigation-btn">
            {inv.isPending && inv.variables === "baseline" ? "Reasoning without memory…" : "Baseline (no memory)"}
          </Button>
          <p className="text-[11px] text-muted-foreground">Live Groq + Hindsight calls. Usually 10–40s.</p>
          {d && <ResolutionDialog incidentId={id} suggested={latest?.result.suggested_resolution} investigationId={latest?.id} />}
        </div>
      </aside>

      <section className="space-y-5 min-w-0">
        <div className="rounded-lg border border-border bg-card/80 p-5 relative overflow-hidden" data-testid="investigate-stream-output">
          {inv.isPending && <div className="absolute top-0 left-0 h-0.5 w-1/4 bg-gradient-to-r from-violet-500 to-cyan-400 animate-scan" />}
          {latest ? <InvestigationView inv={latest} showMemories={false} /> : <EmptyState title="No investigation yet" hint="Run an investigation — the agent recalls Hindsight memory, calls tools and returns a structured analysis." testId="workspace-empty" />}
        </div>
        <div className="rounded-lg border border-border bg-card/80 p-5" data-testid="workspace-chat">
          <p className="text-sm font-semibold mb-3">Ask the investigation agent</p>
          <div className="space-y-3 max-h-[480px] overflow-y-auto pr-1">
            {(chat.data ?? []).map((m) => (
              <div key={m.id} className={m.role === "user" ? "ml-auto max-w-[85%] rounded-lg bg-violet-600/20 border border-violet-500/30 p-3" : "max-w-[95%] rounded-lg bg-black/30 border border-border p-3"} data-testid={`chat-message-${m.role}`}>
                <div className="prose prose-invert prose-sm max-w-none text-sm text-slate-200 [&_p]:my-1"><Markdown>{m.content}</Markdown></div>
                {m.role === "assistant" && (
                  <div className="mt-2 grid sm:grid-cols-2 gap-2 text-[11px]">
                    <div><p className="font-mono text-emerald-300">EVIDENCE</p><ul className="list-disc pl-4 text-muted-foreground">{m.payload.evidence?.map((e, i) => <li key={i}>{e}</li>)}</ul></div>
                    <div><p className="font-mono text-amber-300">ASSUMPTIONS</p><ul className="list-disc pl-4 text-muted-foreground">{m.payload.assumptions?.map((e, i) => <li key={i}>{e}</li>)}</ul></div>
                    {m.payload.uncertainty && <p className="sm:col-span-2 text-muted-foreground"><span className="font-mono text-cyan-300">UNCERTAINTY </span>{m.payload.uncertainty}</p>}
                    <p className="sm:col-span-2 font-mono text-[10px] text-muted-foreground">{m.payload.memories?.length ?? 0} memories recalled · {m.payload.referenced_memory_ids?.length ?? 0} cited · {fmtDate(m.created_at)}</p>
                  </div>
                )}
              </div>
            ))}
            {ask.isPending && <p className="text-xs font-mono text-cyan-300" data-testid="chat-thinking">Recalling memory and reasoning…</p>}
          </div>
          <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (msg.trim()) ask.mutate(msg.trim()); }}>
            <Textarea rows={2} value={msg} onChange={(e) => setMsg(e.target.value)} placeholder="e.g. Is this the same failure as last time? What would rule it out?" data-testid="chat-input"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (msg.trim() && !busy) ask.mutate(msg.trim()); } }} />
            <Button type="submit" disabled={busy || !msg.trim() || !canAi} data-testid="chat-send-btn"><Send className="size-4" /></Button>
          </form>
        </div>
      </section>

      <aside className="space-y-3">
        <div className="rounded-lg border border-cyan-500/30 bg-card/80 p-4">
          <p className="font-mono text-[10px] tracking-[0.2em] text-cyan-300">MEMORY CONTEXT USED</p>
          <p className="text-xs text-muted-foreground mt-1">{latest ? `Recall query: “${latest.recall_query || "— (baseline, memory disabled)"}”` : "Memories appear here after an investigation."}</p>
          {latest && latest.tool_calls.length > 0 && (
            <div className="mt-2 space-y-1">{latest.tool_calls.map((t, i) => <p key={i} className="font-mono text-[10px] text-violet-300" data-testid={`tool-call-${i}`}>tool → {t.tool}({JSON.stringify(t.arguments)}) · {t.result_count} results</p>)}</div>
          )}
        </div>
        {(latest?.memories_used ?? []).map((m) => <MemoryCard key={m.id} m={m} highlighted={latest?.result.related_incidents.some((r) => r.memory_ids.includes(m.id))} />)}
        {lastAnswer?.payload.memories && lastAnswer.payload.memories.length > 0 && (
          <>
            <p className="font-mono text-[10px] tracking-[0.2em] text-cyan-300 pt-2">RECALLED FOR LAST QUESTION</p>
            {lastAnswer.payload.memories.slice(0, 5).map((m) => <MemoryCard key={`c-${m.id}`} m={m} highlighted={lastAnswer.payload.referenced_memory_ids?.includes(m.id)} />)}
          </>
        )}
      </aside>
    </div>
    </>
  );
}
