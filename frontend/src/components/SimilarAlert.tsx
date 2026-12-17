import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { apiGet } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { IncidentOut, SimilarOut } from "@/lib/types";
import { useCan } from "@/lib/workspace";

// Banner on an OPEN incident when this workspace's Hindsight memory holds an engineer-verified fix for
// a semantically similar incident. Scores are Hindsight's own semantic similarity; nothing is estimated.
export default function SimilarAlert({ inc }: { inc: IncidentOut }) {
  const { can, ready } = useCan();
  const open = inc.status === "new" || inc.status === "investigating";
  const q = useQuery({
    queryKey: ["similar", inc.id],
    queryFn: () => apiGet<SimilarOut>(`/incidents/${inc.id}/similar`),
    enabled: ready && open && can("memory:recall"),
    staleTime: 120_000,
    retry: false,
  });
  if (!open || !q.data || q.data.matches.length === 0) return null;
  const d = q.data;
  return (
    <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/[0.07] p-4 mb-5" data-testid="similar-alert">
      <div className="flex items-start gap-3">
        <ShieldCheck className="size-5 text-emerald-300 shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold text-emerald-200" data-testid="similar-alert-title">
            {inc.team_id ? "Your team" : "You"} already verified a fix for a similar incident
          </p>
          <p className="text-[11px] text-muted-foreground mt-0.5">
            Hindsight meaning-based recall · shown only when semantic similarity ≥ {d.threshold.toFixed(2)} · {d.considered} memories checked
            {d.below_threshold > 0 ? `, ${d.below_threshold} verified memories below threshold ignored` : ""}
          </p>
          <div className="mt-3 space-y-3">
            {d.matches.map((m) => (
              <div key={m.incident_id} className="rounded-md border border-border bg-background/60 p-3" data-testid={`similar-match-${m.incident_id}`}>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Link to={`/incidents/${m.incident_id}`} className="font-mono text-violet-300 hover:underline" data-testid={`similar-match-link-${m.incident_id}`}>{m.ref}</Link>
                  <span className="text-slate-200 truncate">{m.title}</span>
                  <span className="text-[11px] font-mono text-muted-foreground">{m.service} · {m.status}</span>
                  <span className="ml-auto rounded border border-emerald-500/40 px-1.5 py-0.5 font-mono text-[11px] text-emerald-300" data-testid={`similar-match-score-${m.incident_id}`}>
                    semantic {m.semantic.toFixed(3)}{m.keyword != null ? ` · keyword ${m.keyword.toFixed(1)}` : ""}
                  </span>
                </div>
                {m.fix && (
                  <div className="mt-2 text-xs space-y-1" data-testid={`similar-match-fix-${m.incident_id}`}>
                    <p><span className="text-emerald-300 font-medium">Verified fix:</span> {m.fix.action}</p>
                    {m.fix.root_cause && <p className="text-slate-400"><span className="text-slate-300">Root cause:</span> {m.fix.root_cause}</p>}
                    <p className="text-[11px] text-muted-foreground">verified by {m.fix.verified_by} · {fmtDate(m.fix.verified_at)}</p>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
