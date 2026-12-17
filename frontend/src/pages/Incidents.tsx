import { useState } from "react";
import { UserCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { PageHeader } from "@/components/AppShell";
import { EmptyState, SeverityBadge, StatusBadge } from "@/components/bits";
import IncidentForm from "@/components/IncidentForm";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { buttonVariants } from "@/components/ui/button";
import { apiGet, apiPost } from "@/lib/api";
import { SEVERITIES, STATUSES, errMsg, fmtDate, incRef } from "@/lib/format";
import type { IncidentCreate, IncidentList, IncidentOut } from "@/lib/types";
import { getSessionUser, useCan, useWorkspaceId } from "@/lib/workspace";

const ALL = "all";

export function IncidentsPage() {
  const { can } = useCan();
  const [q, setQ] = useState("");
  const [severity, setSeverity] = useState(ALL);
  const [status, setStatus] = useState(ALL);
  const [service, setService] = useState(ALL);
  const [mine, setMine] = useState(false);
  const isTeam = useWorkspaceId() !== "personal"; // assignments only exist on team incidents (handoffs)
  const me = getSessionUser();
  const params = new URLSearchParams();
  if (mine && isTeam) params.set("assignee", "me");
  if (q.trim()) params.set("q", q.trim());
  if (severity !== ALL) params.set("severity", severity);
  if (status !== ALL) params.set("status", status);
  if (service !== ALL) params.set("service", service);
  const list = useQuery({ queryKey: ["incidents", params.toString()], queryFn: () => apiGet<IncidentList>(`/incidents?${params}`) });
  const services = useQuery({ queryKey: ["services"], queryFn: () => apiGet<string[]>("/incidents/services") });
  const filter = (label: string, value: string, set: (v: string) => void, opts: string[], id: string) => (
    <Select value={value} onValueChange={set}>
      <SelectTrigger className="w-40" data-testid={id}><SelectValue>{(v: string) => (v === ALL ? `All ${label}` : v)}</SelectValue></SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>All {label}</SelectItem>
        {opts.map((o) => <SelectItem key={o} value={o} data-testid={`${id}-option-${o}`}>{o}</SelectItem>)}
      </SelectContent>
    </Select>
  );
  return (
    <div data-testid="incidents-list-root">
      <PageHeader kicker="Incident management" title="Incidents" testId="incidents-title">
        {can("incident:write") && <Link to="/incidents/new" className={buttonVariants({ size: "sm" })} data-testid="incidents-new-btn">New incident</Link>}
      </PageHeader>
      <div className="flex flex-wrap gap-2 mb-4">
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, error, signature…" className="w-full sm:w-72" data-testid="incident-search-input" />
        {filter("severities", severity, setSeverity, SEVERITIES, "filter-severity")}
        {filter("statuses", status, setStatus, STATUSES, "filter-status")}
        {filter("services", service, setService, services.data ?? [], "filter-service")}
        {isTeam && (
          <Button variant={mine ? "default" : "outline"} size="sm" className="h-9" aria-pressed={mine}
            onClick={() => setMine((v) => !v)} data-testid="filter-assigned-to-me">
            <UserCheck className="size-4" /> Assigned to me
          </Button>
        )}
      </div>
      <div className="rounded-lg border border-border bg-card/80">
        {list.data?.items.length === 0 ? (
          <div className="p-6"><EmptyState title={mine ? "Nothing assigned to you" : "No incidents match"} hint={mine ? "Incidents a teammate hands off to you appear here." : "Adjust the filters or report a new incident."} testId="incidents-empty" /></div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow><TableHead>ID</TableHead><TableHead>Title</TableHead><TableHead>Service</TableHead><TableHead>Severity</TableHead><TableHead>Status</TableHead><TableHead>Occurred</TableHead></TableRow>
            </TableHeader>
            <TableBody>
              {(list.data?.items ?? []).map((i) => (
                <TableRow key={i.id} data-testid={`incident-table-row-${i.id}`}>
                  <TableCell className="font-mono text-xs text-violet-300">{incRef(i.ref)}</TableCell>
                  <TableCell className="max-w-md"><Link to={`/incidents/${i.id}`} className="hover:text-cyan-300 transition-colors" data-testid={`incident-link-${i.id}`}>{i.title}</Link>{i.is_demo && <span className="ml-2 text-[10px] font-mono text-amber-300">DEMO DATA</span>}{i.assignee_id && i.assignee_id === me && <span className="ml-2 text-[10px] font-mono text-cyan-300" data-testid={`incident-assigned-me-${i.id}`}>ASSIGNED TO YOU</span>}</TableCell>
                  <TableCell className="font-mono text-xs">{i.service}</TableCell>
                  <TableCell><SeverityBadge s={i.severity} /></TableCell>
                  <TableCell><StatusBadge s={i.status} /></TableCell>
                  <TableCell className="text-xs text-muted-foreground">{fmtDate(i.occurred_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </div>
      <p className="mt-2 text-xs text-muted-foreground font-mono" data-testid="incidents-total">{list.data ? `${list.data.total} incidents` : ""}</p>
    </div>
  );
}

export function IncidentNewPage() {
  const nav = useNavigate();
  const { can, ready, role } = useCan();
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (b: IncidentCreate) => apiPost<IncidentOut>("/incidents", b),
    onSuccess: (inc) => {
      toast.success(`${incRef(inc.ref)} created`);
      qc.invalidateQueries({ queryKey: ["incidents"] });
      qc.invalidateQueries({ queryKey: ["analytics"] });
      nav(`/incidents/${inc.id}/investigate`);
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  if (ready && !can("incident:write"))
    return <EmptyState title="Read-only workspace" hint={`Your role (${role}) cannot report incidents in this workspace.`} testId="incident-create-forbidden" />;
  return (
    <div className="max-w-4xl" data-testid="incident-create-root">
      <PageHeader kicker="Report" title="New incident" testId="incident-create-title" />
      <div className="rounded-lg border border-border bg-card/80 p-5">
        <IncidentForm submitLabel="Create & open investigation" pending={m.isPending} onSubmit={(v) => m.mutate(v)} />
      </div>
    </div>
  );
}
