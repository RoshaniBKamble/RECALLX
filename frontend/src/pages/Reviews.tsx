import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CalendarRange, CheckCircle2, Repeat, XCircle } from "lucide-react";
import { PageHeader } from "@/components/AppShell";
import { EmptyState, Stat } from "@/components/bits";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { apiGet } from "@/lib/api";
import { errMsg, fmtDate } from "@/lib/format";
import { fmtMinutes } from "@/pages/Learning";
import type { ReviewFix, WeeklyReview } from "@/lib/types";
import { useCurrentWorkspace } from "@/lib/workspace";

const card = "rounded-lg border border-border bg-card/80 p-4";

function FixRow({ f, kind }: { f: ReviewFix; kind: "ok" | "fail" }) {
  return (
    <div className="py-2.5" data-testid={`review-${kind}-row-${f.incident_id}`}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Link to={`/incidents/${f.incident_id}`} className="font-mono text-violet-300 hover:underline">{f.ref}</Link>
        <span className="text-slate-200">{f.title}</span>
        <span className="text-[11px] font-mono text-muted-foreground">{f.service}</span>
        {f.ttr_minutes != null && <span className="ml-auto font-mono text-[11px] text-emerald-300">fixed in {fmtMinutes(f.ttr_minutes)}</span>}
      </div>
      <p className="text-xs mt-1"><span className={kind === "ok" ? "text-emerald-300" : "text-red-300"}>{kind === "ok" ? "Fix:" : "Tried:"}</span> {f.action}</p>
      {f.root_cause && <p className="text-xs text-slate-400">Root cause: {f.root_cause}</p>}
      {f.notes && <p className="text-xs text-slate-400">Notes: {f.notes}</p>}
      <p className="text-[11px] text-muted-foreground">{f.by} · {fmtDate(f.at)}</p>
    </div>
  );
}

export default function ReviewsPage() {
  const cur = useCurrentWorkspace();
  const [week, setWeek] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["review", week ?? "current"],
    queryFn: () => apiGet<WeeklyReview>(`/reviews/weekly${week ? `?week=${week}` : ""}`),
  });
  const d = q.data;
  const weeks = d ? Array.from(new Set([d.week_start, ...d.available_weeks])).sort().reverse() : [];
  return (
    <div data-testid="reviews-page-root">
      <PageHeader kicker={cur.data?.team_name ? `Team · ${cur.data.team_name}` : "Personal workspace"} title="Weekly incident review" testId="reviews-title">
        <Select value={d?.week_start ?? ""} onValueChange={(v) => setWeek(v)}>
          <SelectTrigger className="w-52 text-xs" data-testid="reviews-week-select">
            <SelectValue>{(v) => (v ? `Week of ${v}` : "Select week")}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {weeks.map((w) => <SelectItem key={w} value={w} data-testid={`reviews-week-option-${w}`}>Week of {w}</SelectItem>)}
          </SelectContent>
        </Select>
      </PageHeader>
      {q.isError && <EmptyState title="Review unavailable" hint={errMsg(q.error)} testId="reviews-error" />}
      {d && (
        <>
          <p className="text-xs text-muted-foreground -mt-3 mb-4 flex items-center gap-1.5" data-testid="reviews-range">
            <CalendarRange className="size-3.5" /> {d.week_start} → {d.week_end} (UTC) · computed from this workspace's incident and resolution records
          </p>
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 mb-5">
            <Stat label="Opened" value={d.totals.opened} accent="text-slate-100" testId="review-stat-opened" />
            <Stat label="Verified fixes" value={d.totals.verified_fixes} accent="text-emerald-300" testId="review-stat-verified" />
            <Stat label="Failed attempts" value={d.totals.failed_attempts} accent="text-red-300" testId="review-stat-failed" />
            <Stat label="Handoffs" value={d.totals.handoffs} accent="text-cyan-300" testId="review-stat-handoffs" />
            <Stat label="Still open" value={d.totals.still_open_from_week} accent="text-amber-300" testId="review-stat-open" />
            <Stat label="Median time to fix" value={fmtMinutes(d.totals.median_ttr_minutes)} accent="text-slate-100" sub={d.totals.median_ttr_minutes == null ? "no verified fix this week" : undefined} testId="review-stat-ttr" />
          </div>
          <div className="grid lg:grid-cols-2 gap-4">
            <div className={card} data-testid="review-confirmed-fixes">
              <p className="text-sm font-semibold flex items-center gap-2"><CheckCircle2 className="size-4 text-emerald-300" />Confirmed fixes ({d.confirmed_fixes.length})</p>
              {d.confirmed_fixes.length === 0 ? <p className="text-xs text-muted-foreground mt-2">No fix was verified this week.</p> : (
                <div className="divide-y divide-border">{d.confirmed_fixes.map((f) => <FixRow key={f.incident_id + f.at} f={f} kind="ok" />)}</div>
              )}
            </div>
            <div className={card} data-testid="review-failed-attempts">
              <p className="text-sm font-semibold flex items-center gap-2"><XCircle className="size-4 text-red-300" />Failed attempts ({d.failed_attempts.length})</p>
              {d.failed_attempts.length === 0 ? <p className="text-xs text-muted-foreground mt-2">No failed attempt was recorded this week.</p> : (
                <div className="divide-y divide-border">{d.failed_attempts.map((f) => <FixRow key={f.incident_id + f.at} f={f} kind="fail" />)}</div>
              )}
            </div>
            <div className={`${card} lg:col-span-2`} data-testid="review-recurring">
              <p className="text-sm font-semibold flex items-center gap-2"><Repeat className="size-4 text-amber-300" />Incidents that keep coming back ({d.recurring.length})</p>
              <p className="text-[11px] text-muted-foreground">Same extracted error signature seen at least twice in this workspace, with at least one occurrence this week.</p>
              {d.recurring.length === 0 ? <p className="text-xs text-muted-foreground mt-2">No repeating error signature this week.</p> : (
                <div className="divide-y divide-border mt-1">
                  {d.recurring.map((g) => (
                    <div key={g.signature} className="py-2.5 text-xs" data-testid="review-recurring-group">
                      <p className="font-mono text-[11px] text-amber-200 break-all">{g.signature}</p>
                      <p className="mt-1">
                        <b>{g.occurrences_total}</b> occurrences in total · <b>{g.occurrences_in_week}</b> this week ({g.refs_in_week.join(", ")}) · services {g.services.join(", ")}
                      </p>
                      <p className="text-muted-foreground">first seen {fmtDate(g.first_seen)} · last {fmtDate(g.last_seen)} · {g.has_verified_fix ? <span className="text-emerald-300">a verified fix exists</span> : <span className="text-red-300">no verified fix yet</span>}</p>
                    </div>
                  ))}
                </div>
              )}
              {d.ai_links.length > 0 && (
                <div className="mt-3 border-t border-border pt-2" data-testid="review-ai-links">
                  <p className="text-[11px] font-mono text-cyan-300 uppercase">Same-failure links cited by AI investigations this week (not engineer-verified)</p>
                  {d.ai_links.map((l, i) => <p key={i} className="text-xs mt-1"><span className="font-mono">{l.ref} ↔ {l.related_ref}</span> <span className="text-muted-foreground">{l.explanation}</span></p>)}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
